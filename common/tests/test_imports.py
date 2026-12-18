"""Lectura de archivos y reconocimiento de columnas de la importación."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from common import imports
from common.imports import ImportField

FIELDS = (
    ImportField("name", "Nombre", ("descripcion", "producto"), required=True),
    ImportField("sku", "SKU", ("codigo", "clave", "code")),
    ImportField("barcode", "Código de barras", ("barcode",)),
    ImportField("category", "Categoría", ("departamento", "grupo", "group")),
    ImportField("cost", "Costo", ("precio compra", "cost")),
    ImportField("price", "Precio de venta", ("precio", "precio venta", "price", "precio1")),
)


def _upload(content: bytes, name: str = "datos.csv") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content)


def _xlsx(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# --- Texto ------------------------------------------------------------------------


def test_normalize_ignores_case_accents_and_signs() -> None:
    assert imports.normalize("  Precio_Compra ($) ") == "precio compra"
    assert imports.normalize("Categoría") == "categoria"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1,234.50", "1234.50"),
        ("1.234,50", "1234.50"),
        ("12,5", "12.5"),
        ("1,500", "1500"),
        ("16 %", "16"),
        ("45 MXN", "45"),
        ("abc", "abc"),
    ],
)
def test_parse_number_understands_common_formats(text: str, expected: str) -> None:
    assert imports.parse_number(text) == expected


# --- Lectura ----------------------------------------------------------------------


def test_reads_csv_with_semicolons_and_windows_encoding() -> None:
    content = "Código;Descripción;Precio\n001;Cuaderno pequeño;12,50\n\n".encode("cp1252")

    table = imports.read_table(_upload(content))

    assert table.columns == ["Código", "Descripción", "Precio"]
    assert table.rows == [(2, ["001", "Cuaderno pequeño", "12,50"])]


def test_reads_the_first_sheet_of_an_xlsx_keeping_barcodes_whole() -> None:
    content = _xlsx([["Name", "Barcode", "Price"], ["Lápiz", 7501234567890, 8.5], [None, None]])

    table = imports.read_table(_upload(content, "productos.xlsx"))

    assert table.columns == ["Name", "Barcode", "Price"]
    assert table.rows == [(2, ["Lápiz", "7501234567890", "8.5"])]


def test_untitled_and_repeated_columns_get_their_own_name() -> None:
    table = imports.read_table(_upload(b"Precio,,Precio\n1,2,3\n"))

    assert table.columns == ["Precio", "Columna 2", "Precio (2)"]


def test_rejects_old_xls_files_and_empty_files() -> None:
    with pytest.raises(imports.ImportFileError, match=r"\.xls"):
        imports.read_table(_upload(b"\xd0\xcf\x11\xe0" + b"\0" * 32, "viejo.xls"))
    with pytest.raises(imports.ImportFileError, match="no trae datos"):
        imports.read_table(_upload(b"\n\n"))


def test_rejects_too_many_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(imports, "MAX_IMPORT_ROWS", 2)

    with pytest.raises(imports.ImportTooManyRowsError):
        imports.read_table(_upload(b"Nombre\na\nb\nc\n"))


def test_rejects_a_damaged_xlsx() -> None:
    with pytest.raises(imports.ImportFileError):
        imports.read_table(_upload(imports.XLSX_SIGNATURE + b"no es un zip", "roto.xlsx"))


# --- Columnas ---------------------------------------------------------------------


def test_guess_by_content_when_the_title_is_longer() -> None:
    mapping = imports.guess_mapping(["Nombre del artículo", "Precio público"], FIELDS)

    assert mapping["name"] == "Nombre del artículo"
    assert mapping["price"] == "Precio público"


def test_chosen_mapping_must_name_real_columns_and_required_fields() -> None:
    columns = ["Artículo", "Importe"]

    guessed = imports.resolve_mapping(columns, FIELDS, None)
    assert imports.missing_fields(FIELDS, guessed) == ["name"]
    with pytest.raises(imports.ImportMappingError, match="Otra"):
        imports.resolve_mapping(columns, FIELDS, {"name": "Otra"})
    with pytest.raises(imports.ImportMappingError, match="desconocidos"):
        imports.resolve_mapping(columns, FIELDS, {"name": "Artículo", "color": "Importe"})

    chosen = imports.resolve_mapping(columns, FIELDS, {"name": "Artículo", "price": "Importe"})
    assert chosen["name"] == "Artículo"
    assert chosen["sku"] is None
    assert imports.missing_fields(FIELDS, chosen) == []
