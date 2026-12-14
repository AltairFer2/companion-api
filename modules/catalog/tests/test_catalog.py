"""Catálogo: categorías, impuestos, productos y variantes."""

import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from rest_framework.test import APIClient

from common import testing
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

    unnamed = owner.patch(
        f"/products/{product['id']}/", {"variants": [{"sku": "PLA-X", "price": "1"}]}
    )
    assert unnamed.status_code == 422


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
@pytest.mark.parametrize("resource", ["categories", "taxes", "products"])
def test_permissions_by_role_and_action(
    owner: Actor, role: str, can_manage: bool, resource: str
) -> None:
    bodies: dict[str, dict[str, Any]] = {
        "categories": {"name": "Nueva"},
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
