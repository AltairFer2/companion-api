"""Catálogo: categorías, impuestos, productos y variantes."""

import uuid
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from common import imports, testing
from common.errors import NotFoundError
from common.permissions import (
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    ROLE_WAREHOUSE,
)
from common.testing import Actor, acting_as
from modules.catalog import services
from modules.catalog.models import PRODUCT_TYPE_WITH_VARIANTS

pytestmark = pytest.mark.django_db

UNIT_PIECE = 1
UNIT_KILOGRAM = 2
TAX_TYPE_VAT = 1


def _tax(actor: Actor, name: str = "IVA 16 %", rate: str = "16", **extra: Any) -> dict[str, Any]:
    """El impuesto con ese nombre. Un negocio nuevo ya trae el "IVA 16 %"."""
    existing = [tax for tax in actor.get("/taxes/").data["results"] if tax["name"] == name]
    if existing:
        return dict(existing[0])
    response = actor.post(
        "/taxes/", {"name": name, "tax_type_id": TAX_TYPE_VAT, "rate": rate, **extra}
    )
    assert response.status_code == 201, response.data
    return dict(response.data)


def _product(actor: Actor, **overrides: Any) -> dict[str, Any]:
    body = {
        "name": "Cuaderno profesional",
        "unit_id": UNIT_PIECE,
        "variants": [{"sku": "CUA-001", "price": "45.50", "cost": "30"}],
        **overrides,
    }
    response = actor.post("/products/", body)
    assert response.status_code == 201, response.data
    return dict(response.data)


# --- Catálogos globales -----------------------------------------------------------


def test_global_catalogs_are_public_and_in_english() -> None:
    response = APIClient().get(f"{testing.API}/catalogs/")

    assert response.status_code == 200
    units = {unit["key"]: unit for unit in response.data["units"]}
    assert units["kilogramo"] == {
        "id": UNIT_KILOGRAM,
        "key": "kilogramo",
        "name": "Kilogramo",
        "abbreviation": "kg",
        "allows_decimals": True,
    }
    assert {item["key"] for item in response.data["product_types"]} == {
        "simple",
        "con_variantes",
        "servicio",
        "receta",
    }
    assert response.data["business_types"]


# --- Negocio nuevo ----------------------------------------------------------------


def test_a_new_business_starts_with_vat_and_the_categories_of_its_type(owner: Actor) -> None:
    taxes = owner.get("/taxes/").data["results"]
    categories = owner.get("/categories/", page_size=100).data["results"]

    assert [(tax["name"], tax["rate"], tax["is_default"]) for tax in taxes] == [
        ("IVA 16 %", "16.0000", True)
    ]
    names = [category["name"] for category in categories]
    assert names[0] == "Cuadernos y libretas"
    assert "Copias, impresiones y servicios" in names
    assert "Herramienta manual" not in names
    brands = [brand["name"] for brand in owner.get("/brands/", page_size=100).data["results"]]
    assert {"Scribe", "Bic"} <= set(brands)
    assert "Truper" not in brands


def test_suggested_categories_are_added_once_and_can_be_extended(owner: Actor) -> None:
    owner.post("/categories/", {"name": "Uniformes"})
    before = owner.get("/categories/", page_size=100).data["count"]

    with acting_as(owner.tenant_id):
        added = services.add_suggested_categories(testing.BUSINESS_TYPE_STATIONERY)

    assert added == 0
    assert owner.get("/categories/", page_size=100).data["count"] == before


def test_businesses_registered_before_get_their_categories(owner: Actor) -> None:
    # Un negocio que cambió de giro, o que se registró antes de las sugerencias.
    hardware_store = 2
    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "UPDATE sis.sis_negocio SET id_tipo_negocio_fk = %s WHERE id_negocio_pk = %s",
            [hardware_store, str(owner.tenant_id)],
        )
    before = owner.get("/categories/", page_size=100).data["count"]
    output = StringIO()

    call_command("prepare_catalogs", stdout=output)
    call_command("prepare_catalogs", stdout=StringIO())

    names = [row["name"] for row in owner.get("/categories/", page_size=100).data["results"]]
    brands = [row["name"] for row in owner.get("/brands/", page_size=100).data["results"]]
    added = len(names) - before
    assert added > 0
    assert "categorías y marcas nuevas" in output.getvalue()
    assert "Herramienta manual" in names
    # Recibe las marcas de su nuevo giro sin perder las que ya tenía.
    assert {"Truper", "Scribe"} <= set(brands)


def test_the_suggested_categories_catalog_is_public() -> None:
    response = APIClient().get(f"{testing.API}/catalogs/")

    suggested = response.data["suggested_categories"]
    assert {row["business_type_id"] for row in suggested} == {1, 2, 3, 4, 5}
    notebooks = next(row for row in suggested if row["key"] == "papeleria.cuadernos")
    assert "cuaderno" in notebooks["keywords"].split()
    presentations = [
        row["name"]
        for row in response.data["suggested_presentations"]
        if row["suggested_category_id"] == notebooks["id"]
    ]
    assert "Profesional" in presentations
    assert any(row["name"] == "Scribe" for row in response.data["suggested_brands"])


def test_a_product_carries_its_brand(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Marca propia"}).data

    product = _product(owner, brand=brand["id"])

    assert (str(product["brand"]), product["brand_name"]) == (str(brand["id"]), "Marca propia")
    found = owner.get("/products/", search="marca propia").data["results"]
    assert [row["id"] for row in found] == [product["id"]]


# --- Categorías -------------------------------------------------------------------


def test_categories_can_be_nested_but_never_in_a_cycle(owner: Actor) -> None:
    school = owner.post("/categories/", {"name": "Escolar"}).data
    notebooks = owner.post("/categories/", {"name": "Cuadernos", "parent": school["id"]}).data

    cycle = owner.patch(f"/categories/{school['id']}/", {"parent": notebooks["id"]})
    itself = owner.patch(f"/categories/{school['id']}/", {"parent": school["id"]})

    assert str(notebooks["parent"]) == school["id"]
    assert cycle.status_code == itself.status_code == 422
    assert cycle.data["code"] == "categoria_en_ciclo"
    children = owner.get("/categories/", parent=school["id"]).data["results"]
    assert [child["name"] for child in children] == ["Cuadernos"]


def test_the_same_name_cannot_repeat_at_the_same_level(owner: Actor) -> None:
    owner.post("/categories/", {"name": "Escolar"})

    again = owner.post("/categories/", {"name": "Escolar"})

    assert again.status_code == 409
    assert again.data["code"] == "duplicado"


def test_a_category_in_use_cannot_be_deactivated(owner: Actor) -> None:
    category = owner.post("/categories/", {"name": "Escolar"}).data
    product = _product(owner, category=category["id"])

    blocked = owner.delete(f"/categories/{category['id']}/")
    owner.delete(f"/products/{product['id']}/")
    allowed = owner.delete(f"/categories/{category['id']}/")

    assert blocked.status_code == 422
    assert blocked.data["code"] == "categoria_en_uso"
    assert allowed.status_code == 204


# --- Impuestos --------------------------------------------------------------------


@pytest.mark.parametrize("rate", ["-1", "100.01", "abc"])
def test_a_tax_rate_must_be_a_percentage(owner: Actor, rate: str) -> None:
    response = owner.post("/taxes/", {"name": "Raro", "tax_type_id": TAX_TYPE_VAT, "rate": rate})

    assert response.status_code == 400
    assert "rate" in response.data["fields"]


def test_a_tax_in_use_cannot_be_deactivated(owner: Actor) -> None:
    tax = _tax(owner)
    _product(owner, tax_ids=[tax["id"]])

    response = owner.delete(f"/taxes/{tax['id']}/")

    assert response.status_code == 422
    assert response.data["code"] == "impuesto_en_uso"


# --- Productos --------------------------------------------------------------------


def test_a_simple_product_is_saved_with_its_variant_and_taxes(owner: Actor) -> None:
    tax = _tax(owner)

    product = _product(owner, tax_ids=[tax["id"]])

    assert product["tax_ids"] == [tax["id"]]
    assert product["product_type_id"] == 1
    assert product["tracks_inventory"] is True
    assert len(product["variants"]) == 1
    variant = product["variants"][0]
    assert (variant["sku"], variant["price"], variant["cost"]) == ("CUA-001", "45.50", "30.0000")
    assert variant["name"] is None


def test_a_new_product_gets_the_default_taxes(owner: Actor) -> None:
    default = _tax(owner, is_default=True)
    _tax(owner, "IEPS 8 %", "8")

    product = _product(owner)
    untaxed = _product(owner, name="Libro", variants=[{"sku": "LIB-1", "price": "100"}], tax_ids=[])

    assert product["tax_ids"] == [default["id"]]
    assert untaxed["tax_ids"] == []


def test_a_quick_product_only_needs_a_name_and_a_price(owner: Actor) -> None:
    first = owner.post("/products/", {"name": "Lápiz", "variants": [{"price": "8"}]})
    # La app manda `null` cuando el campo queda vacío; una cadena vacía vale lo mismo.
    second = owner.post("/products/", {"name": "Goma", "variants": [{"sku": None, "price": "5"}]})
    typed = _product(owner, variants=[{"sku": "P000010", "price": "1"}])
    third = owner.post("/products/", {"name": "Regla", "variants": [{"price": "12"}]})

    assert first.status_code == 201, first.data
    assert first.data["unit_id"] == UNIT_PIECE
    assert first.data["tax_ids"] != []
    assert first.data["variants"][0]["sku"] == "P000001"
    assert second.data["variants"][0]["sku"] == "P000002"
    assert typed["variants"][0]["sku"] == "P000010"
    assert third.data["variants"][0]["sku"] == "P000011"


def test_editing_a_variant_without_sku_keeps_its_sku(owner: Actor) -> None:
    product = _product(owner)
    variant = product["variants"][0]

    response = owner.patch(
        f"/products/{product['id']}/",
        {"variants": [{"id": variant["id"], "sku": None, "price": "50"}]},
    )

    assert response.status_code == 200, response.data
    assert response.data["variants"][0]["sku"] == "CUA-001"
    assert response.data["variants"][0]["price"] == "50.00"


def test_a_product_needs_a_variant(owner: Actor) -> None:
    missing = owner.post("/products/", {"name": "Sin variante", "unit_id": UNIT_PIECE})
    two = owner.post(
        "/products/",
        {
            "name": "Simple con dos",
            "unit_id": UNIT_PIECE,
            "variants": [{"sku": "A", "price": "1"}, {"sku": "B", "price": "2"}],
        },
    )

    assert missing.status_code == 400
    assert "variants" in missing.data["fields"]
    assert two.status_code == 422
    assert two.data["code"] == "variantes_invalidas"
    assert owner.get("/products/").data["count"] == 0


def test_presentations_decide_whether_a_product_has_variants(owner: Actor) -> None:
    """La app no pregunta el tipo: una presentación con nombre, o varias, lo deciden."""
    named = owner.post(
        "/products/",
        {"name": "Cuaderno", "variants": [{"name": "Profesional raya", "price": "45"}]},
    )
    several = owner.post(
        "/products/",
        {
            "name": "Lápiz",
            "product_type_id": 1,
            "variants": [{"name": "HB", "price": "8"}, {"name": "2B", "price": "9"}],
        },
    )
    back_to_simple = owner.patch(
        f"/products/{named.data['id']}/",
        {"variants": [{"id": named.data["variants"][0]["id"], "name": None, "price": "45"}]},
    )
    service = owner.post(
        "/products/",
        {"name": "Copias", "product_type_id": 3, "variants": [{"name": "Carta", "price": "1"}]},
    )

    assert named.status_code == 201, named.data
    assert named.data["product_type_id"] == PRODUCT_TYPE_WITH_VARIANTS
    assert named.data["variants"][0]["name"] == "Profesional raya"
    assert several.status_code == 201, several.data
    assert sorted(v["name"] for v in several.data["variants"]) == ["2B", "HB"]
    assert back_to_simple.data["product_type_id"] == 1
    assert back_to_simple.data["variants"][0]["name"] is None
    assert service.data["product_type_id"] == 3
    assert service.data["variants"][0]["name"] == "Carta"


def test_a_service_has_no_inventory_and_can_have_presentations(owner: Actor) -> None:
    copies = owner.post(
        "/products/",
        {
            "name": "Copias",
            "is_service": True,
            "variants": [{"name": "Carta", "price": "1"}, {"name": "Oficio", "price": "1.5"}],
        },
    )
    assert copies.status_code == 201, copies.data
    assert copies.data["is_service"] is True
    assert copies.data["product_type_id"] == 3
    assert copies.data["tracks_inventory"] is False
    assert sorted(v["name"] for v in copies.data["variants"]) == ["Carta", "Oficio"]

    product = owner.patch(f"/products/{copies.data['id']}/", {"is_service": False})

    assert product.status_code == 200, product.data
    assert product.data["is_service"] is False
    assert product.data["product_type_id"] == PRODUCT_TYPE_WITH_VARIANTS
    assert product.data["tracks_inventory"] is True


def test_a_product_with_variants_keeps_them_in_step(owner: Actor) -> None:
    product = _product(
        owner,
        name="Playera",
        product_type_id=PRODUCT_TYPE_WITH_VARIANTS,
        variants=[
            {"name": "Chica", "sku": "PLA-CH", "price": "150"},
            {"name": "Grande", "sku": "PLA-GR", "price": "160"},
        ],
    )
    small = next(variant for variant in product["variants"] if variant["name"] == "Chica")

    updated = owner.patch(
        f"/products/{product['id']}/",
        {
            "variants": [
                {"id": small["id"], "name": "Chica", "sku": "PLA-CH", "price": "155"},
                {"name": "Mediana", "sku": "PLA-MD", "price": "158"},
            ]
        },
    )

    assert updated.status_code == 200, updated.data
    by_name = {variant["name"]: variant for variant in updated.data["variants"]}
    assert set(by_name) == {"Chica", "Mediana"}
    assert by_name["Chica"]["id"] == small["id"]
    assert by_name["Chica"]["price"] == "155.00"
    # La que ya no vino quedó inactiva, no borrada.
    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute("SELECT id_estatus_fk FROM ope.ope_variante WHERE sku = 'PLA-GR'")
        assert cursor.fetchone() == (2,)

    # Con varias presentaciones, cada una necesita su nombre.
    unnamed = owner.patch(
        f"/products/{product['id']}/",
        {"variants": [{"name": "Chica", "price": "1"}, {"sku": "PLA-X", "price": "1"}]},
    )
    assert unnamed.status_code == 422
    assert "nombre" in unnamed.data["message"]


def test_a_sku_is_unique_within_the_business(owner: Actor, other_owner: Actor) -> None:
    _product(owner)

    again = owner.post(
        "/products/",
        {"name": "Otro", "unit_id": UNIT_PIECE, "variants": [{"sku": "CUA-001", "price": "1"}]},
    )

    assert again.status_code == 409
    assert owner.get("/products/").data["count"] == 1
    assert _product(other_owner)["variants"][0]["sku"] == "CUA-001"


def test_unknown_references_are_rejected(owner: Actor, other_owner: Actor) -> None:
    foreign_tax = _tax(other_owner)
    foreign_category = other_owner.post("/categories/", {"name": "Ajena"}).data

    with_tax = owner.post(
        "/products/",
        {
            "name": "X",
            "unit_id": UNIT_PIECE,
            "variants": [{"sku": "X", "price": "1"}],
            "tax_ids": [foreign_tax["id"]],
        },
    )
    with_category = owner.post(
        "/products/",
        {
            "name": "Y",
            "unit_id": UNIT_PIECE,
            "variants": [{"sku": "Y", "price": "1"}],
            "category": foreign_category["id"],
        },
    )
    with_unit = owner.post(
        "/products/", {"name": "Z", "unit_id": 999, "variants": [{"sku": "Z", "price": "1"}]}
    )

    assert with_tax.status_code == 422
    assert with_tax.data["code"] == "impuesto_desconocido"
    assert with_category.status_code == 400
    assert with_unit.status_code == 422
    assert with_unit.data["code"] == "referencia_invalida"
    assert owner.get("/products/").data["count"] == 0


def test_products_are_searched_by_name_and_sku_and_filtered(owner: Actor) -> None:
    category = owner.post("/categories/", {"name": "Escolar"}).data
    _product(owner, category=category["id"])
    _product(owner, name="Lápiz", variants=[{"sku": "LAP-9", "price": "5"}])

    by_name = owner.get("/products/", search="cuaderno").data["results"]
    by_sku = owner.get("/products/", search="LAP-9").data["results"]
    by_category = owner.get("/products/", category=category["id"]).data["results"]

    assert [product["name"] for product in by_name] == ["Cuaderno profesional"]
    assert [product["name"] for product in by_sku] == ["Lápiz"]
    assert [product["category_name"] for product in by_category] == ["Escolar"]


def test_variants_list_what_can_be_sold(owner: Actor) -> None:
    tax = _tax(owner)
    product = _product(owner, tax_ids=[tax["id"]])
    hidden = _product(owner, name="Descontinuado", variants=[{"sku": "OLD", "price": "1"}])
    owner.delete(f"/products/{hidden['id']}/")

    listed = owner.get("/variants/").data["results"]
    found = owner.get("/variants/", sku="CUA-001").data["results"]

    assert [variant["sku"] for variant in listed] == ["CUA-001"]
    assert found[0]["product_name"] == "Cuaderno profesional"
    assert found[0]["product_id"] == product["id"]
    assert found[0]["tax_ids"] == [tax["id"]]
    assert found[0]["unit_id"] == UNIT_PIECE

    repriced = owner.patch(f"/variants/{found[0]['id']}/", {"price": "50", "version": 1})
    assert repriced.status_code == 200
    assert repriced.data["price"] == "50.00"
    assert owner.post("/variants/", {"sku": "N", "price": "1"}).status_code == 405
    assert owner.delete(f"/variants/{found[0]['id']}/").status_code == 405


def test_changes_are_logged_and_nothing_is_deleted(owner: Actor) -> None:
    product = _product(owner)

    owner.delete(f"/products/{product['id']}/")

    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_estatus_fk, actualizado_por FROM ope.ope_producto WHERE id_producto_pk = %s",
            [product["id"]],
        )
        assert cursor.fetchone() == (2, owner.user_id)
        cursor.execute(
            "SELECT count(*) FROM aud.aud_bitacora "
            "WHERE tabla = 'ope_producto' AND id_registro = %s",
            [product["id"]],
        )
        assert cursor.fetchone() == (3,)
    assert owner.post(f"/products/{product['id']}/reactivate/").data["is_active"] is True


# --- Permisos y aislamiento --------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "can_manage"),
    [
        (ROLE_ADMIN, True),
        (ROLE_MANAGER, True),
        (ROLE_CASHIER, False),
        (ROLE_WAREHOUSE, False),
        (ROLE_VIEWER, False),
    ],
)
@pytest.mark.parametrize("resource", ["categories", "brands", "taxes", "products"])
def test_permissions_by_role_and_action(
    owner: Actor, role: str, can_manage: bool, resource: str
) -> None:
    bodies: dict[str, dict[str, Any]] = {
        "categories": {"name": "Nueva"},
        "brands": {"name": "Nueva"},
        "taxes": {"name": "IVA 8 %", "tax_type_id": TAX_TYPE_VAT, "rate": "8"},
        "products": {"name": "Nuevo", "unit_id": 1, "variants": [{"sku": "N-1", "price": "1"}]},
    }
    existing = owner.post(
        f"/{resource}/",
        {**bodies[resource], "name": "Existente"}
        | ({"variants": [{"sku": "E-1", "price": "1"}]} if resource == "products" else {}),
    ).data
    member = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", role)
    allowed, denied = (201, 200, 204, 200), (403, 403, 403, 403)

    results = (
        member.post(f"/{resource}/", bodies[resource]).status_code,
        member.patch(f"/{resource}/{existing['id']}/", {"name": "Cambiado"}).status_code,
        member.delete(f"/{resource}/{existing['id']}/").status_code,
        member.post(f"/{resource}/{existing['id']}/reactivate/").status_code,
    )

    assert member.get(f"/{resource}/").status_code == 200
    assert member.get("/variants/").status_code == 200
    assert results == (allowed if can_manage else denied)


def test_one_business_never_reaches_the_catalog_of_another(
    owner: Actor, other_owner: Actor
) -> None:
    product = _product(owner)
    variant_id = product["variants"][0]["id"]

    assert other_owner.get("/products/").data["count"] == 0
    assert other_owner.get("/variants/").data["count"] == 0
    assert other_owner.get(f"/products/{product['id']}/").status_code == 404
    assert other_owner.patch(f"/products/{product['id']}/", {"name": "Robado"}).status_code == 404
    assert other_owner.delete(f"/products/{product['id']}/").status_code == 404
    assert other_owner.patch(f"/variants/{variant_id}/", {"price": "0"}).status_code == 404
    # Tampoco puede colgarle una variante suya a un producto ajeno.
    own = _product(other_owner, name="Propio", variants=[{"sku": "P", "price": "1"}])
    hijack = other_owner.patch(
        f"/products/{own['id']}/",
        {"variants": [{"id": variant_id, "sku": "CUA-001", "price": "0"}]},
    )
    assert hijack.status_code in (200, 409)
    assert owner.get(f"/variants/{variant_id}/").data["price"] == "45.50"

    with acting_as(other_owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM ope.ope_producto WHERE id_producto_pk = %s", [product["id"]]
        )
        assert cursor.fetchone() == (0,)
        cursor.execute(
            "UPDATE ope.ope_variante SET precio = 0 WHERE id_variante_pk = %s", [variant_id]
        )
        assert cursor.rowcount == 0


# --- API pública para otros módulos -------------------------------------------------


def test_sellable_variants_carry_the_price_photo(owner: Actor) -> None:
    tax = _tax(owner)
    product = _product(owner, unit_id=UNIT_KILOGRAM, tax_ids=[tax["id"]])
    variant_id = uuid.UUID(product["variants"][0]["id"])

    with acting_as(owner.tenant_id):
        sellable = services.sellable_variants([variant_id])[variant_id]
        with pytest.raises(NotFoundError):
            services.sellable_variants([uuid.uuid7()])

    assert sellable.description == "Cuaderno profesional"
    assert sellable.price == Decimal("45.50")
    assert sellable.allows_decimals is True
    assert [(rate.name, rate.rate) for rate in sellable.taxes] == [("IVA 16 %", Decimal("16.0000"))]


# --- Imagen del producto --------------------------------------------------------------


def test_a_product_carries_the_image_uploaded_by_the_business(owner: Actor) -> None:
    image = testing.uploaded_image_url(owner)

    product = _product(owner, image_url=image)

    assert product["image_url"] == image
    # Editar otro dato no obliga a subir la imagen otra vez.
    renamed = owner.patch(f"/products/{product['id']}/", {"name": "Cuaderno", "image_url": image})
    assert renamed.status_code == 200, renamed.data
    assert renamed.data["image_url"] == image
    removed = owner.patch(f"/products/{product['id']}/", {"image_url": None})
    assert removed.data["image_url"] is None


def test_a_product_image_must_belong_to_the_business(owner: Actor, other_owner: Actor) -> None:
    foreign = testing.uploaded_image_url(other_owner)
    body = {
        "name": "Cuaderno profesional",
        "unit_id": UNIT_PIECE,
        "variants": [{"sku": "CUA-001", "price": "45.50"}],
    }

    for url in (foreign, "https://sitio-ajeno.example/producto.png"):
        response = owner.post("/products/", {**body, "image_url": url})

        assert response.status_code == 422
        assert response.data["code"] == "imagen_desconocida"
    assert owner.get("/products/").data["count"] == 0


# --- Sugerencias al capturar ------------------------------------------------------


def _category_id(owner: Actor, name: str) -> str:
    categories = owner.get("/categories/", page_size=100).data["results"]
    return str(next(category["id"] for category in categories if category["name"] == name))


def test_the_name_suggests_category_brand_and_presentations(owner: Actor) -> None:
    response = owner.get("/products/suggest/", name="Cuadernos profesionales Scribe")

    assert response.status_code == 200, response.data
    assert str(response.data["category"]) == _category_id(owner, "Cuadernos y libretas")
    brands = owner.get("/brands/", search="Scribe").data["results"]
    assert str(response.data["brand"]) == str(brands[0]["id"])
    assert "Profesional" in response.data["presentations"]


@pytest.mark.parametrize(
    ("name", "is_service"),
    [
        ("CURP", True),
        ("Lápiz HB", False),
        ("Duplicado de llave", True),
        ("Llave Stilson 14", False),
        ("Corte de vidrio", True),
        ("Disco de corte", False),
        ("Recarga Telcel 100", True),
        ("Servicio a domicilio", True),
        ("Recibo de luz", True),
        ("Block de recibos", False),
    ],
)
def test_the_name_tells_a_service_from_a_product(owner: Actor, name: str, is_service: bool) -> None:
    """Con las palabras de servicio de cada giro, sin confundir «Disco de corte»."""
    response = owner.get("/products/suggest/", name=name)

    assert response.status_code == 200, response.data
    assert response.data["is_service"] is is_service


def test_plurals_and_accents_still_match(owner: Actor) -> None:
    response = owner.get("/products/suggest/", name="LÁPICES de colores")

    assert str(response.data["category"]) == _category_id(
        owner, "Escritura: plumas, lápices y marcadores"
    )


def test_with_the_category_chosen_only_its_presentations_are_suggested(owner: Actor) -> None:
    paper = _category_id(owner, "Papel, cartulinas y hojas")

    response = owner.get("/products/suggest/", name="Cuaderno", category=paper)

    assert response.data["category"] is None
    assert "Carta" in response.data["presentations"]
    assert "Profesional" not in response.data["presentations"]


def test_an_unknown_name_suggests_nothing(owner: Actor) -> None:
    response = owner.get("/products/suggest/", name="xyzzy")

    assert response.data == {
        "category": None,
        "brand": None,
        "presentations": [],
        "is_service": False,
    }


def test_own_categories_are_suggested_by_their_name(owner: Actor) -> None:
    uniforms = owner.post("/categories/", {"name": "Uniformes"}).data

    response = owner.get("/products/suggest/", name="Uniforme escolar talla 8")

    assert str(response.data["category"]) == str(uniforms["id"])


# --- Importación desde otro sistema ----------------------------------------------

ELEVENTA_CSV = (
    "Código,Descripción,Precio Costo,Precio Venta,Departamento\n"
    '750100,Cuaderno profesional raya,30,"$45.50",Cuadernos\n'
    '750200,Lápiz HB,"3,5",8,Escritura\n'
).encode()


def _products_by_sku(actor: Actor) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for product in actor.get("/products/", page_size=100).data["results"]:
        for variant in product["variants"]:
            found[variant["sku"]] = {**product, "variant": variant}
    return found


@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        (
            ["Código", "Descripción", "Precio Costo", "Precio Venta", "Departamento"],
            {
                "name": "Descripción",
                "sku": "Código",
                "category": "Departamento",
                "cost": "Precio Costo",
                "price": "Precio Venta",
            },
        ),
        (
            ["Code", "Name", "Group", "Barcode", "Cost", "Price", "Description"],
            {
                "name": "Name",
                "sku": "Code",
                "barcode": "Barcode",
                "category": "Group",
                "cost": "Cost",
                "price": "Price",
                "description": "Description",
            },
        ),
        (
            ["Clave", "Descripción", "Marca", "Precio Compra", "Precio1"],
            {
                "name": "Descripción",
                "sku": "Clave",
                "brand": "Marca",
                "cost": "Precio Compra",
                "price": "Precio1",
            },
        ),
    ],
    ids=["eleventa", "aronium", "sicar"],
)
def test_import_recognizes_the_columns_of_other_systems(
    columns: list[str], expected: dict[str, str]
) -> None:
    mapping = imports.guess_mapping(columns, services.PRODUCT_IMPORT_FIELDS)

    assert {key: column for key, column in mapping.items() if column} == expected


def test_import_preview_reports_every_row_and_saves_nothing(owner: Actor) -> None:
    response = testing.import_file(owner, "products", ELEVENTA_CSV)

    assert response.status_code == 200, response.data
    assert response.data["applied"] is False
    assert response.data["mapping"]["name"] == "Descripción"
    assert response.data["totals"] == {"created": 2, "updated": 0, "failed": 0}
    assert [row["title"] for row in response.data["rows"]] == [
        "Cuaderno profesional raya",
        "Lápiz HB",
    ]
    assert {"750100", "750200"}.isdisjoint(_products_by_sku(owner))
    assert "Escritura" not in {c["name"] for c in owner.get("/categories/").data["results"]}


def test_import_creates_products_with_their_category_and_prices(owner: Actor) -> None:
    response = testing.import_file(owner, "products", ELEVENTA_CSV, confirm=True)

    assert response.status_code == 200, response.data
    assert response.data["applied"] is True
    products = _products_by_sku(owner)
    notebook, pencil = products["750100"], products["750200"]
    assert notebook["category_name"] == "Cuadernos"  # la sugerida que ya tenía el negocio
    assert pencil["category_name"] == "Escritura"
    assert Decimal(notebook["variant"]["price"]) == Decimal("45.50")
    assert Decimal(pencil["variant"]["cost"]) == Decimal("3.5")
    names = [c["name"] for c in owner.get("/categories/", page_size=100).data["results"]]
    assert names.count("Cuadernos") == 1


def test_importing_again_updates_by_sku_without_duplicating(owner: Actor) -> None:
    testing.import_file(owner, "products", ELEVENTA_CSV, confirm=True)
    new_prices = "Código,Descripción,Precio Venta\n750100,Cuaderno profesional raya,49\n"

    response = testing.import_file(owner, "products", new_prices.encode(), confirm=True)

    assert response.data["totals"] == {"created": 0, "updated": 1, "failed": 0}
    notebook = _products_by_sku(owner)["750100"]
    assert Decimal(notebook["variant"]["price"]) == Decimal("49")
    assert Decimal(notebook["variant"]["cost"]) == Decimal("30")  # sin columna de costo, se queda
    matching = owner.get("/products/", search="Cuaderno profesional raya").data["results"]
    assert len(matching) == 1


def test_import_skips_rows_with_errors_and_saves_the_rest(owner: Actor) -> None:
    content = (
        b"Nombre,Precio,Marca\n"
        b"Goma blanca,6,Pelikan\n"
        b"Sacapuntas,barato,\n"
        b",10,\n"
        b"Goma blanca,7,Pelikan\n"
    )

    response = testing.import_file(owner, "products", content, confirm=True)

    rows = response.data["rows"]
    assert [row["action"] for row in rows] == ["created", "failed", "failed", "updated"]
    assert rows[1]["row"] == 3
    assert rows[1]["message"].startswith("Precio de venta:")
    assert rows[2]["message"].startswith("Nombre:")
    erasers = owner.get("/products/", search="Goma blanca").data["results"]
    assert len(erasers) == 1
    assert erasers[0]["brand_name"] == "Pelikan"
    assert Decimal(erasers[0]["variants"][0]["price"]) == Decimal("7")
    assert not owner.get("/products/", search="Sacapuntas").data["results"]


def test_import_uses_the_barcode_as_sku_and_accepts_a_chosen_mapping(owner: Actor) -> None:
    content = "Artículo,EAN,Importe\nTijeras escolares,7501234567890,25\n".encode()
    mapping = {"name": "Artículo", "barcode": "EAN", "price": "Importe"}

    response = testing.import_file(owner, "products", content, mapping=mapping, confirm=True)

    assert response.data["totals"]["created"] == 1, response.data
    assert _products_by_sku(owner)["7501234567890"]["name"] == "Tijeras escolares"


def test_import_asks_for_the_required_columns_before_reading_rows(owner: Actor) -> None:
    content = b"Color,Talla\nrojo,M\n"

    preview = testing.import_file(owner, "products", content)
    confirmed = testing.import_file(owner, "products", content, confirm=True)

    assert preview.status_code == 200, preview.data
    assert preview.data["missing_fields"] == ["name"]
    assert preview.data["columns"] == ["Color", "Talla"]
    assert preview.data["rows"] == []
    assert confirmed.status_code == 422
    assert confirmed.data["code"] == "columnas_invalidas"


# Así exporta Aronium su reporte de existencias: sin precio por pieza.
ARONIUM_STOCK_CSV = (
    "#,Código,Grupo de productos,Producto,Cant.,UM,Cost price,Cost bef. tax,"
    "Costo incl. impuesto,Base imponible,Total\n"
    "1,800,(none),ABACO DE MADERA,3,,21.40,64.20,64.20,105,105\n"
    "2,801,(none),BORRADOR,-2,,3,-6,-6,-14,-14\n"
    "3,802,(none),CARPETA,0,,10,0,0,0,0\n"
).encode()


def test_import_takes_the_price_from_an_aronium_stock_report(owner: Actor) -> None:
    response = testing.import_file(owner, "products", ARONIUM_STOCK_CSV, confirm=True)

    assert response.status_code == 200, response.data
    mapping = response.data["mapping"]
    assert (mapping["cost"], mapping["quantity"], mapping["sales_total"]) == (
        "Cost price",
        "Cant.",
        "Total",
    )
    assert [row["action"] for row in response.data["rows"]] == ["created", "created", "failed"]
    assert "sin existencia" in response.data["rows"][2]["message"]
    products = _products_by_sku(owner)
    assert Decimal(products["800"]["variant"]["price"]) == Decimal("35")
    assert Decimal(products["800"]["variant"]["cost"]) == Decimal("21.40")
    assert Decimal(products["801"]["variant"]["price"]) == Decimal("7")
    assert products["800"]["category"] is None  # «(none)» es sin grupo


def test_import_does_not_touch_another_business(owner: Actor, other_owner: Actor) -> None:
    testing.import_file(owner, "products", ELEVENTA_CSV, confirm=True)

    response = testing.import_file(other_owner, "products", ELEVENTA_CSV, confirm=True)

    assert response.data["totals"] == {"created": 2, "updated": 0, "failed": 0}
    assert Decimal(_products_by_sku(owner)["750100"]["variant"]["price"]) == Decimal("45.50")


@pytest.mark.parametrize(("role", "allowed"), [(ROLE_MANAGER, True), (ROLE_CASHIER, False)])
def test_import_needs_permission_to_create_products(owner: Actor, role: str, allowed: bool) -> None:
    member = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", role)

    response = testing.import_file(member, "products", ELEVENTA_CSV)

    assert response.status_code == (200 if allowed else 403)


def test_import_describes_its_fields_for_correcting_rows(owner: Actor) -> None:
    response = testing.import_file(owner, "products", ARONIUM_STOCK_CSV)

    fields = {field["key"]: field for field in response.data["available_fields"]}
    assert fields["price"]["input"] == "decimal"
    assert fields["kind"]["choices"] == [
        {"value": "producto", "name": "Producto"},
        {"value": "servicio", "name": "Servicio"},
    ]
    assert {"value": "Material escolar", "name": "Material escolar"} in fields["category"][
        "choices"
    ]
    assert fields["quantity"]["editable"] is False
    first = response.data["rows"][0]
    assert first["values"]["name"] == "ABACO DE MADERA"
    assert first["values"]["kind"] == "producto"


def test_import_guesses_services_by_their_name(owner: Actor) -> None:
    content = "Nombre,Precio\nACTA DE NACIMIENTO,35\nActivar OFFICE,250\nLápiz HB,8\n".encode()

    response = testing.import_file(owner, "products", content, confirm=True)

    kinds = [row["values"]["kind"] for row in response.data["rows"]]
    assert kinds == ["servicio", "servicio", "producto"]
    act = owner.get("/products/", search="ACTA DE NACIMIENTO").data["results"][0]
    assert act["is_service"] is True
    assert act["tracks_inventory"] is False


def test_a_service_without_stock_only_asks_for_its_price(owner: Actor) -> None:
    content = "Código,Producto,Cant.,Total\n900,CURP,0,0\n901,Lápiz HB,0,0\n".encode()

    rows = testing.import_file(owner, "products", content).data["rows"]

    assert [row["action"] for row in rows] == ["failed", "failed"]
    assert "es un servicio" in rows[0]["message"]
    assert "sin existencia" in rows[1]["message"]


def test_import_applies_the_corrections_of_each_row(owner: Actor) -> None:
    overrides = {"4": {"price": "15", "kind": "servicio", "category": "Escritura"}}

    response = testing.import_file(
        owner, "products", ARONIUM_STOCK_CSV, overrides=overrides, confirm=True
    )

    assert response.status_code == 200, response.data
    assert [row["action"] for row in response.data["rows"]] == ["created"] * 3
    folder = _products_by_sku(owner)["802"]
    assert Decimal(folder["variant"]["price"]) == Decimal("15")
    assert folder["is_service"] is True
    assert folder["category_name"] == "Escritura"


def test_import_rejects_corrections_of_fields_that_are_not_corrected(owner: Actor) -> None:
    response = testing.import_file(
        owner, "products", ARONIUM_STOCK_CSV, overrides={"2": {"quantity": "5"}}
    )

    assert response.status_code == 422
    assert response.data["code"] == "columnas_invalidas"
