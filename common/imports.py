"""Importación de registros desde un archivo CSV o Excel, para traer datos de otro sistema.

Cada recurso declara un `Importer`: sus campos, con los nombres con que otros
sistemas (Aronium, Eleventa, SICAR, una hoja de Excel) suelen titular la
columna, cómo encontrar el registro que ya existe y cómo convertir una fila en
el cuerpo de su serializador. Lo demás vive aquí: leer el archivo, reconocer
las columnas y reportar el resultado fila por fila.

Cada fila se valida con el mismo serializador y el mismo servicio que el
formulario, así que una fila importada cumple las mismas reglas que una
capturada a mano.
"""

import csv
import io
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, ValidationError

from common.errors import DomainError

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 5000
CSV_DELIMITERS = ",;\t|"
CSV_SAMPLE_CHARS = 4096
# Firmas del contenido: un .xlsx es un ZIP; un .xls viejo, un documento OLE.
XLSX_SIGNATURE = b"PK\x03\x04"
XLS_SIGNATURE = b"\xd0\xcf\x11\xe0"
# Lo que otros sistemas escriben en una celda sin dato, como el «(none)» de Aronium.
EMPTY_MARKERS = frozenset({"", "none", "ninguno", "ninguna", "n a", "null", "sin grupo"})
INPUT_TEXT = "text"
INPUT_DECIMAL = "decimal"
INPUT_CHOICE = "choice"
ACTION_CREATE = "created"
ACTION_UPDATE = "updated"
ACTION_ERROR = "failed"


class ImportFileError(DomainError):
    default_code = "archivo_invalido"
    default_detail = "No se pudo leer el archivo. Guárdalo como .xlsx o .csv e inténtalo de nuevo."


class ImportFileTooLargeError(ImportFileError):
    default_code = "archivo_muy_grande"
    default_detail = (
        f"El archivo pesa más de {MAX_IMPORT_BYTES // (1024 * 1024)} MB. Divídelo en partes."
    )


class ImportTooManyRowsError(ImportFileError):
    default_code = "demasiadas_filas"
    default_detail = f"El archivo trae más de {MAX_IMPORT_ROWS} filas. Divídelo en partes."


class ImportMappingError(DomainError):
    default_code = "columnas_invalidas"
    default_detail = "Revisa qué columna corresponde a cada dato."


@dataclass(frozen=True)
class ImportField:
    """Un dato que se puede traer del archivo.

    `synonyms` son los títulos de columna con que otros sistemas lo llaman.
    """

    key: str
    label: str
    synonyms: tuple[str, ...] = ()
    required: bool = False
    # Cómo se corrige en la tabla de la vista previa: texto, número o una opción.
    input: str = INPUT_TEXT
    # Opciones de un campo `choice`, como (valor, nombre). Se piden al armar el
    # reporte porque pueden depender del negocio, como sus categorías.
    choices: Callable[[], list[tuple[str, str]]] | None = None
    # Un dato que solo sirve para calcular otro, como la cantidad, no se corrige.
    editable: bool = True


# Opciones de un campo `choice` cuando el negocio todavía no tiene ninguna.
NO_CHOICES: list[tuple[str, str]] = []


@dataclass(frozen=True)
class Importer[ModelT]:
    """Lo que un recurso declara para poder importarse.

    `find_existing` recibe los valores de la fila y devuelve el registro que se
    actualiza, o `None` para crear uno. `to_payload` arma el cuerpo que valida
    el serializador del recurso.
    """

    fields: tuple[ImportField, ...]
    find_existing: Callable[[Mapping[str, str]], ModelT | None]
    to_payload: Callable[[Mapping[str, str], ModelT | None], dict[str, Any]]
    # Completa la fila antes de guardarla, como adivinar si es un servicio. Lo
    # que agrega se ve en la vista previa y la persona lo puede corregir.
    prepare: Callable[[dict[str, str], ModelT | None], dict[str, str]] | None = None


@dataclass(frozen=True)
class Table:
    """Lo leído del archivo: los títulos y, por fila, su número y sus celdas como texto."""

    columns: list[str]
    rows: list[tuple[int, list[str]]]


@dataclass(frozen=True)
class RowResult:
    row: int
    action: str
    title: str
    message: str = ""
    # Lo que se tomó de la fila, ya con sus correcciones: con esto se corrige.
    values: dict[str, str] = field(default_factory=dict)


@dataclass
class ImportReport:
    available_fields: list[dict[str, Any]]
    columns: list[str]
    mapping: dict[str, str | None]
    # Campos obligatorios sin columna: hasta elegirla, no se revisa ninguna fila.
    missing_fields: list[str] = field(default_factory=list)
    rows: list[RowResult] = field(default_factory=list)
    applied: bool = False

    @property
    def totals(self) -> dict[str, int]:
        counts = {ACTION_CREATE: 0, ACTION_UPDATE: 0, ACTION_ERROR: 0}
        for result in self.rows:
            counts[result.action] += 1
        return counts


# --- Texto ------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Minúsculas, sin acentos y sin signos: "Precio Compra $" y "precio_compra" coinciden."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain.casefold()).split())


THOUSANDS_ONLY = re.compile(r"^-?\d{1,3}(,\d{3})+$")


def parse_number(text: str) -> str:
    """Convierte "$1,234.50", "1.234,50" o "16 %" en "1234.50"; lo que no parezca número
    se devuelve igual, para que el serializador diga qué está mal."""
    cleaned = re.sub(r"[\s$%]|mxn", "", text, flags=re.IGNORECASE)
    if "," in cleaned and "." in cleaned:
        decimal_mark = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        thousands = "." if decimal_mark == "," else ","
        cleaned = cleaned.replace(thousands, "").replace(decimal_mark, ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", "" if THOUSANDS_ONLY.match(cleaned) else ".")
    return cleaned or text


# --- Lectura del archivo -----------------------------------------------------------


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    # Excel guarda los códigos de barras como número: 7501234567890.0 debe ser "7501234567890".
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value).strip()


def _read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Los sistemas de escritorio de Windows suelen exportar en Windows-1252.
        text = content.decode("cp1252", errors="replace")
    try:
        dialect: Any = csv.Sniffer().sniff(text[:CSV_SAMPLE_CHARS], delimiters=CSV_DELIMITERS)
    except csv.Error:
        dialect = csv.excel
    return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), dialect)]


def _read_xlsx(content: bytes) -> list[list[str]]:
    # openpyxl usa defusedxml por sí solo cuando está instalado.
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as error:  # el archivo dañado puede fallar de muchas formas
        raise ImportFileError() from error
    try:
        sheet = workbook.worksheets[0]
        rows: list[list[str]] = []
        for values in sheet.iter_rows(values_only=True):
            rows.append([_cell_text(value) for value in values])
            if len(rows) > MAX_IMPORT_ROWS + 1:
                raise ImportTooManyRowsError()
        return rows
    finally:
        workbook.close()


def _unique_columns(header: Sequence[str]) -> list[str]:
    columns: list[str] = []
    for position, title in enumerate(header, start=1):
        name = title or f"Columna {position}"
        candidate, copy = name, 2
        while candidate in columns:
            candidate, copy = f"{name} ({copy})", copy + 1
        columns.append(candidate)
    return columns


def read_table(upload: UploadedFile) -> Table:
    """Lee la primera hoja de un .xlsx o un .csv. La primera fila con datos son los títulos."""
    if (upload.size or 0) > MAX_IMPORT_BYTES:
        raise ImportFileTooLargeError()
    upload.seek(0)
    content = upload.read()
    if content.startswith(XLS_SIGNATURE):
        raise ImportFileError("Es un archivo .xls antiguo. Guárdalo como .xlsx o .csv.")
    raw = _read_xlsx(content) if content.startswith(XLSX_SIGNATURE) else _read_csv(content)
    numbered = [(number, cells) for number, cells in enumerate(raw, start=1) if any(cells)]
    if not numbered:
        raise ImportFileError("El archivo no trae datos.")
    _, header = numbered[0]
    if len(numbered) - 1 > MAX_IMPORT_ROWS:
        raise ImportTooManyRowsError()
    width = len(header)
    rows = [(number, (cells + [""] * width)[:width]) for number, cells in numbered[1:]]
    return Table(columns=_unique_columns(header), rows=rows)


# --- Columnas ----------------------------------------------------------------------


def _names_of(import_field: ImportField) -> list[str]:
    return [normalize(name) for name in (import_field.label, *import_field.synonyms)]


def _same_title(title: str, name: str) -> bool:
    return title == name


def _title_contains(title: str, name: str) -> bool:
    return f" {name} " in f" {title} "


def guess_mapping(columns: Sequence[str], fields: Iterable[ImportField]) -> dict[str, str | None]:
    """Qué columna corresponde a cada campo: primero por título exacto, luego por contenido."""
    fields = list(fields)
    mapping: dict[str, str | None] = {item.key: None for item in fields}
    taken: set[str] = set()
    normalized = {column: normalize(column) for column in columns}
    strategies: list[Callable[[str, str], bool]] = [_same_title, _title_contains]
    for matches in strategies:
        for item in fields:
            if mapping[item.key] is not None:
                continue
            names = _names_of(item)
            column = next(
                (
                    column
                    for column in columns
                    if column not in taken and any(matches(normalized[column], n) for n in names)
                ),
                None,
            )
            if column is not None:
                mapping[item.key] = column
                taken.add(column)
    return mapping


def resolve_mapping(
    columns: Sequence[str], fields: Sequence[ImportField], chosen: Mapping[str, Any] | None
) -> dict[str, str | None]:
    """La asignación que eligió la persona o, si no eligió, la que se adivina."""
    if chosen is None:
        mapping = guess_mapping(columns, fields)
    else:
        known = {item.key for item in fields}
        unknown = set(chosen) - known
        if unknown:
            raise ImportMappingError(f"Campos desconocidos: {', '.join(sorted(unknown))}.")
        mapping = {item.key: chosen.get(item.key) or None for item in fields}
        missing_columns = {c for c in mapping.values() if c is not None} - set(columns)
        if missing_columns:
            raise ImportMappingError(f"El archivo no trae la columna «{missing_columns.pop()}».")
    return mapping


def missing_fields(fields: Iterable[ImportField], mapping: Mapping[str, str | None]) -> list[str]:
    """Los campos obligatorios que todavía no tienen columna."""
    return [item.key for item in fields if item.required and mapping.get(item.key) is None]


# --- Ejecución ---------------------------------------------------------------------


def _messages(detail: Any, labels: Mapping[str, str], key: str | None = None) -> list[str]:
    """Aplana los errores del serializador: {"variants": [{"price": ["..."]}]} → "Precio: ..."."""
    if isinstance(detail, Mapping):
        return [m for name, value in detail.items() for m in _messages(value, labels, name)]
    if isinstance(detail, list):
        return [m for value in detail for m in _messages(value, labels, key)]
    label = labels.get(key or "")
    text = str(detail)
    return [f"{label}: {text}" if label else text]


def _row_values(
    table: Table, cells: list[str], mapping: Mapping[str, str | None]
) -> dict[str, str]:
    positions = {column: index for index, column in enumerate(table.columns)}
    return {
        key: cells[positions[column]]
        for key, column in mapping.items()
        if column is not None and normalize(cells[positions[column]]) not in EMPTY_MARKERS
    }


def run[ModelT](
    table: Table,
    importer: Importer[ModelT],
    mapping: dict[str, str | None],
    save: Callable[[dict[str, Any], ModelT | None], None],
    *,
    confirm: bool,
    payload_labels: Mapping[str, str] | None = None,
    overrides: Mapping[int, Mapping[str, str]] | None = None,
) -> ImportReport:
    """Procesa cada fila con `save`. Sin `confirm` todo se deshace al final: es la vista previa.

    La vista previa recorre el mismo camino que la importación real, así que
    también detecta los repetidos dentro del mismo archivo. Una fila con error
    se deshace sola y no detiene a las demás.
    """
    labels = {item.key: item.label for item in importer.fields} | dict(payload_labels or {})
    overrides = overrides or {}
    report = ImportReport(
        available_fields=[_describe(item) for item in importer.fields],
        columns=table.columns,
        mapping=mapping,
        missing_fields=missing_fields(importer.fields, mapping),
    )
    if report.missing_fields:
        if confirm:
            raise ImportMappingError("Elige primero la columna de cada dato obligatorio.")
        return report
    with transaction.atomic():
        for number, cells in table.rows:
            values = _row_values(table, cells, mapping) | dict(overrides.get(number, {}))
            values = {key: value for key, value in values.items() if value}
            report.rows.append(_import_row(number, values, importer, save, labels))
        report.applied = confirm
        if not confirm:
            transaction.set_rollback(True)
    return report


def _describe(item: ImportField) -> dict[str, Any]:
    """Un campo como lo necesita la app para asignarle columna y para corregirlo."""
    choices = item.choices() if item.choices is not None else NO_CHOICES
    return {
        "key": item.key,
        "title": item.label,
        "is_required": item.required,
        "input": item.input,
        "editable": item.editable,
        "choices": [{"value": value, "name": name} for value, name in choices],
    }


def check_overrides(
    fields: Iterable[ImportField], overrides: Mapping[str, Any] | None
) -> dict[int, dict[str, str]]:
    """Las correcciones por fila (`{"9": {"price": "35"}}`), solo de campos que se corrigen."""
    editable = {item.key for item in fields if item.editable}
    checked: dict[int, dict[str, str]] = {}
    for row, changes in (overrides or {}).items():
        if not str(row).isdigit() or not isinstance(changes, Mapping):
            raise ImportMappingError("Las correcciones van por número de fila.")
        unknown = set(changes) - editable
        if unknown:
            raise ImportMappingError(f"No se puede corregir: {', '.join(sorted(unknown))}.")
        checked[int(row)] = {key: str(value or "").strip() for key, value in changes.items()}
    return checked


def _import_row[ModelT](
    number: int,
    values: dict[str, str],
    importer: Importer[ModelT],
    save: Callable[[dict[str, Any], ModelT | None], None],
    labels: Mapping[str, str],
) -> RowResult:
    existing: ModelT | None = None
    title = values.get("name") or next(iter(values.values()), "")
    try:
        with transaction.atomic():
            existing = importer.find_existing(values)
            if importer.prepare is not None:
                values = importer.prepare(values, existing)
            save(importer.to_payload(values, existing), existing)
    except ValidationError as error:
        message = "; ".join(_messages(error.detail, labels))
        return RowResult(number, ACTION_ERROR, title, message, values)
    except APIException as error:
        return RowResult(number, ACTION_ERROR, title, str(error.detail), values)
    except IntegrityError:
        message = "Ya existe un registro con esos datos."
        return RowResult(number, ACTION_ERROR, title, message, values)
    action = ACTION_UPDATE if existing is not None else ACTION_CREATE
    return RowResult(number, action, title, values=values)
