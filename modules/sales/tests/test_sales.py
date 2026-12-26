"""La venta de mostrador, de punta a punta."""

import uuid
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.db import connection

from common import testing
from common.constants import EVENT_PENDING, STATUS_ACTIVE
from common.events import EVENT_TYPE_IDS, SALE_COMPLETED
from common.permissions import ROLE_ADMIN, ROLE_CASHIER, ROLE_VIEWER, ROLE_WAREHOUSE
from common.testing import Actor, acting_as
from modules.sales import services

pytestmark = pytest.mark.django_db

UNIT_PIECE = 1
UNIT_KILOGRAM = 2
TAX_TYPE_VAT = 1
STATE_COMPLETED = 1
STATE_CANCELLED = 2


def _attach_device(actor: Actor, owner: Actor, series: str = "A") -> dict[str, Any]:
    """Enrola un dispositivo y liga a él la sesión de `actor`."""
    device = owner.post(
        "/devices/",
        {
            "name": f"Caja {series}",
            "branch_id": str(owner.branch_id),
            "platform": "android",
            "series": series,
        },
    ).data
    grant = actor.post(
        "/auth/device/", {"device_id": device["id"], "device_credential": device["credential"]}
    )
    assert grant.status_code == 200, grant.data
    actor.use(grant.data)
    return dict(device)


def _variant(
    owner: Actor, sku: str, price: str, *, taxed: bool = True, unit: int = UNIT_PIECE
) -> str:
    taxes = owner.get("/taxes/").data["results"]
    if taxed and not taxes:
        taxes = [
            owner.post(
                "/taxes/", {"name": "IVA 16 %", "tax_type_id": TAX_TYPE_VAT, "rate": "16"}
            ).data
        ]
    product = owner.post(
        "/products/",
        {
            "name": f"Producto {sku}",
            "unit_id": unit,
            "tax_ids": [taxes[0]["id"]] if taxed else [],
            "variants": [{"sku": sku, "price": price, "cost": "10"}],
        },
    )
    assert product.status_code == 201, product.data
    return str(product.data["variants"][0]["id"])


def _method(actor: Actor, name: str = "Efectivo") -> str:
    methods = actor.get("/payment-methods/").data["results"]
    return str(next(method["id"] for method in methods if method["name"] == name))


@pytest.fixture
def seller(owner: Actor) -> Actor:
    """El propietario, con su sesión ligada a un dispositivo enrolado."""
    _attach_device(owner, owner)
    return owner


def test_a_sale_with_two_lines_and_taxes_is_recorded_whole(seller: Actor) -> None:
    notebook = _variant(seller, "CUA", "116.00")
    book = _variant(seller, "LIB", "50.00", taxed=False)

    response = seller.post(
        "/sales/",
        {
            "lines": [
                {"variant_id": notebook, "quantity": "2"},
                {"variant_id": book, "quantity": "1", "discount": "5.00"},
            ],
            "payments": [{"payment_method": _method(seller), "amount": "300.00"}],
        },
    )

    assert response.status_code == 201, response.data
    sale = response.data
    assert sale["folio"] == "A-000001"
    assert sale["state_id"] == STATE_COMPLETED
    assert (sale["subtotal"], sale["tax_total"], sale["discount_total"]) == (
        "245.00",
        "32.00",
        "5.00",
    )
    assert (sale["total"], sale["paid_total"], sale["change"]) == ("277.00", "300.00", "23.00")
    assert sale["seller_id"] == str(seller.user_id)
    assert sale["branch_id"] == str(seller.branch_id)

    first, second = sale["lines"]
    assert (first["description"], first["unit_price"], first["tax"], first["total"]) == (
        "Producto CUA",
        "116.00",
        "32.00",
        "232.00",
    )
    assert [(tax["rate"], tax["amount"]) for tax in first["taxes"]] == [("16.0000", "32.00")]
    assert (second["discount"], second["tax"], second["total"], second["taxes"]) == (
        "5.00",
        "0.00",
        "45.00",
        [],
    )
    assert sale["payments"][0]["payment_method_name"] == "Efectivo"

    # El evento quedó pendiente de publicar, en la misma transacción, y solo lleva el id.
    with acting_as(seller.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_tipo_evento_fk, id_estado_evento_fk, id_registro_origen::text, "
            "contenido::text FROM sis.sis_evento_pendiente"
        )
        events = cursor.fetchall()
    assert [(row[0], row[1], row[2]) for row in events] == [
        (EVENT_TYPE_IDS[SALE_COMPLETED], EVENT_PENDING, sale["id"])
    ]
    assert events[0][3] == f'{{"id_venta": "{sale["id"]}"}}'


def test_the_price_comes_from_the_catalog_not_from_the_client(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "116.00")

    sale = seller.post(
        "/sales/",
        {
            "lines": [
                {"variant_id": variant, "quantity": "1", "unit_price": "1.00", "total": "1.00"}
            ],
            "payments": [{"payment_method": _method(seller), "amount": "116.00"}],
            "total": "1.00",
        },
    ).data

    assert sale["total"] == "116.00"
    assert sale["lines"][0]["unit_price"] == "116.00"


def test_the_sale_keeps_the_price_photo_after_the_catalog_changes(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "116.00")
    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "116.00"}],
        },
    ).data

    seller.patch(f"/variants/{variant}/", {"price": "200.00"})

    stored = seller.get(f"/sales/{sale['id']}/").data
    assert stored["total"] == "116.00"
    assert stored["lines"][0]["unit_price"] == "116.00"


def test_taxes_are_added_when_prices_do_not_include_them(seller: Actor) -> None:
    seller.put("/properties/precios_incluyen_impuesto/", {"value": "no"})
    variant = _variant(seller, "CUA", "100.00")

    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "116.00"}],
        },
    ).data

    assert (sale["subtotal"], sale["tax_total"], sale["total"]) == ("100.00", "16.00", "116.00")


def test_folios_follow_the_series_of_each_device(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    body = {
        "lines": [{"variant_id": variant, "quantity": "1"}],
        "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
    }
    other_register = testing.login(seller.email)
    _attach_device(other_register, seller, "B")

    folios = [
        seller.post("/sales/", body).data["folio"],
        seller.post("/sales/", body).data["folio"],
        other_register.post("/sales/", body).data["folio"],
    ]

    assert folios == ["A-000001", "A-000002", "B-000001"]


def test_resending_a_sale_does_not_duplicate_it(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    body = {
        "id": str(uuid.uuid7()),
        "lines": [{"variant_id": variant, "quantity": "1"}],
        "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
    }
    key = str(uuid.uuid4())

    first = seller.post("/sales/", body, **{"Idempotency-Key": key})
    again = seller.post("/sales/", body, **{"Idempotency-Key": key})

    assert first.status_code == 201
    assert first.data["id"] == body["id"]
    assert again.status_code == 200
    assert again.data["folio"] == first.data["folio"]
    assert seller.get("/sales/").data["count"] == 1


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"lines": []}, "datos_invalidos"),
        ({"payments": []}, "datos_invalidos"),
        ({"payments": [{"amount": "9.99"}]}, "pago_insuficiente"),
        ({"lines": [{"quantity": "1.5"}]}, "venta_invalida"),
        ({"lines": [{"quantity": "0"}]}, "datos_invalidos"),
        ({"lines": [{"quantity": "1", "discount": "10.01"}]}, "venta_invalida"),
        ({"lines": [{"quantity": "1", "variant_id": str(uuid.uuid7())}]}, "no_encontrado"),
        ({"customer_id": str(uuid.uuid7())}, "no_encontrado"),
    ],
)
def test_invalid_sales_are_rejected_and_nothing_is_stored(
    seller: Actor, change: dict[str, Any], code: str
) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    method = _method(seller)
    body: dict[str, Any] = {
        "lines": [{"variant_id": variant, "quantity": "1"}],
        "payments": [{"payment_method": method, "amount": "10.00"}],
    }
    for key, value in change.items():
        if key in ("lines", "payments") and value:
            body[key] = [{**body[key][0], **value[0]}]
        else:
            body[key] = value

    response = seller.post("/sales/", body)

    assert response.status_code in (400, 404, 422), response.data
    assert response.data["code"] == code
    assert seller.get("/sales/").data["count"] == 0
    with acting_as(seller.tenant_id), connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM sis.sis_evento_pendiente")
        assert cursor.fetchone() == (0,)


def test_change_is_only_given_from_cash(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "100.00", taxed=False)
    cash, card = _method(seller), _method(seller, "Tarjeta")
    lines = [{"variant_id": variant, "quantity": "1"}]

    card_only = seller.post(
        "/sales/", {"lines": lines, "payments": [{"payment_method": card, "amount": "150.00"}]}
    )
    mixed = seller.post(
        "/sales/",
        {
            "lines": lines,
            "payments": [
                {"payment_method": card, "amount": "60.00", "reference": "AUT-123"},
                {"payment_method": cash, "amount": "50.00"},
            ],
        },
    )

    assert card_only.status_code == 422
    assert card_only.data["code"] == "venta_invalida"
    assert mixed.status_code == 201
    assert (mixed.data["paid_total"], mixed.data["change"]) == ("110.00", "10.00")
    assert len(mixed.data["payments"]) == 2


def test_products_sold_by_weight_accept_decimals(seller: Actor) -> None:
    variant = _variant(seller, "QUESO", "187.90", taxed=False, unit=UNIT_KILOGRAM)

    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "0.335"}],
            "payments": [{"payment_method": _method(seller), "amount": "62.95"}],
        },
    )

    assert sale.status_code == 201, sale.data
    assert sale.data["lines"][0]["quantity"] == "0.335"
    assert sale.data["total"] == "62.95"


def test_selling_needs_a_session_attached_to_a_device(owner: Actor) -> None:
    variant = _variant(owner, "CUA", "10.00", taxed=False)

    response = owner.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(owner), "amount": "10.00"}],
        },
    )

    assert response.status_code == 422
    assert response.data["code"] == "dispositivo_requerido"


def test_cancelling_changes_the_state_and_keeps_the_lines(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        },
    ).data

    no_reason = seller.post(f"/sales/{sale['id']}/cancel/", {})
    cancelled = seller.post(f"/sales/{sale['id']}/cancel/", {"reason": "Se cobró dos veces"})
    again = seller.post(f"/sales/{sale['id']}/cancel/", {"reason": "Otra vez"})

    assert no_reason.status_code == 400
    assert cancelled.status_code == 200, cancelled.data
    assert cancelled.data["state_id"] == STATE_CANCELLED
    assert cancelled.data["cancellation_reason"] == "Se cobró dos veces"
    assert cancelled.data["cancelled_at"] is not None
    assert len(cancelled.data["lines"]) == 1
    assert again.status_code == 409
    assert again.data["code"] == "venta_ya_cancelada"
    assert seller.get("/sales/", state_id=STATE_CANCELLED).data["count"] == 1


def test_a_sale_cannot_be_edited_or_deleted(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        },
    ).data

    # El permiso se evalúa antes que el método: una acción sin permiso declarado queda cerrada.
    rejected = (403, 405)
    assert seller.patch(f"/sales/{sale['id']}/", {"notes": "x"}).status_code in rejected
    assert seller.put(f"/sales/{sale['id']}/", {"notes": "x"}).status_code in rejected
    assert seller.delete(f"/sales/{sale['id']}/").status_code in rejected
    assert seller.post(f"/sales/{sale['id']}/reactivate/", {}).status_code == 404
    assert seller.get(f"/sales/{sale['id']}/").data["notes"] == sale["notes"]


@pytest.mark.parametrize(
    ("role", "can_view", "can_sell", "can_cancel"),
    [
        (ROLE_ADMIN, True, True, True),
        (ROLE_CASHIER, True, True, False),
        (ROLE_VIEWER, True, False, False),
        (ROLE_WAREHOUSE, False, False, False),
    ],
)
def test_permissions_by_role(
    seller: Actor, role: str, can_view: bool, can_sell: bool, can_cancel: bool
) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    method = _method(seller)
    body = {
        "lines": [{"variant_id": variant, "quantity": "1"}],
        "payments": [{"payment_method": method, "amount": "10.00"}],
    }
    existing = seller.post("/sales/", body).data
    member = testing.invite(seller, f"{uuid.uuid4().hex[:6]}@example.com", role)
    _attach_device(member, seller, "M")

    assert member.get("/sales/").status_code == (200 if can_view else 403)
    assert member.post("/sales/", body).status_code == (201 if can_sell else 403)
    cancel = member.post(f"/sales/{existing['id']}/cancel/", {"reason": "Prueba"})
    assert cancel.status_code == (200 if can_cancel else 403)


def test_a_cashier_limited_to_a_branch_cannot_sell_in_another(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    north = seller.post("/branches/", {"name": "Norte", "code": "NTE", "time_zone_id": 1}).data
    roles = seller.get("/roles/").data["results"]
    cashier_role = next(role["id"] for role in roles if role["name"] == ROLE_CASHIER)
    seller.post(
        "/invitations/",
        {"email": "norte@example.com", "role": cashier_role, "branch_id": north["id"]},
    )
    cashier = testing.login("norte@example.com")
    _attach_device(cashier, seller, "C")

    response = cashier.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(cashier), "amount": "10.00"}],
        },
    )

    assert response.status_code == 403
    assert response.data["code"] == "sucursal_no_permitida"


def test_one_business_never_reaches_the_sales_of_another(seller: Actor, other_owner: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    sale = seller.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        },
    ).data
    _attach_device(other_owner, other_owner)

    assert other_owner.get("/sales/").data["count"] == 0
    assert other_owner.get(f"/sales/{sale['id']}/").status_code == 404
    assert other_owner.post(f"/sales/{sale['id']}/cancel/", {"reason": "x"}).status_code == 404
    # Ni vender una variante ajena ni cobrar con una forma de pago ajena.
    foreign_variant = other_owner.post(
        "/sales/",
        {
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(other_owner), "amount": "10.00"}],
        },
    )
    assert foreign_variant.status_code == 404
    own_variant = _variant(other_owner, "PROPIO", "10.00", taxed=False)
    foreign_method = other_owner.post(
        "/sales/",
        {
            "lines": [{"variant_id": own_variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        },
    )
    assert foreign_method.status_code == 400

    with acting_as(other_owner.tenant_id), connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM ope.ope_venta")
        assert cursor.fetchone() == (0,)
        cursor.execute("SELECT count(*) FROM ope.ope_venta_partida")
        assert cursor.fetchone() == (0,)


def test_every_business_starts_with_its_payment_methods(owner: Actor, other_owner: Actor) -> None:
    methods = owner.get("/payment-methods/").data["results"]

    assert [method["name"] for method in methods] == [
        "Efectivo",
        "Tarjeta",
        "Transferencia",
        "Crédito",
    ]
    assert owner.get("/payment-methods/").data["count"] == 4
    added = owner.post("/payment-methods/", {"name": "Vales", "payment_type_id": 4})
    assert added.status_code == 201
    assert other_owner.get("/payment-methods/").data["count"] == 4


DEFAULT_METHOD_NAMES = ["Efectivo", "Tarjeta", "Transferencia", "Crédito"]


def _stored_methods(tenant_id: uuid.UUID) -> list[tuple[str, int]]:
    """Nombre y estatus de las formas de pago del negocio en la base, sin pasar por la API."""
    with acting_as(tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT nombre, id_estatus_fk FROM ope.ope_metodo_pago "
            "ORDER BY id_tipo_metodo_pago_fk, nombre"
        )
        return list(cursor.fetchall())


@pytest.fixture
def earlier_business(db: None, monkeypatch: pytest.MonkeyPatch) -> Actor:
    """Un negocio registrado antes de que nacieran con sus formas de pago: no tiene ninguna."""
    with monkeypatch.context() as before:
        before.setattr(services, "ensure_default_payment_methods", lambda: 0)
        return testing.register_business("Abarrotes de antes")


def test_a_business_is_born_with_its_payment_methods(owner: Actor, other_owner: Actor) -> None:
    # Sin consultar `/payment-methods/`: quien vende sin conexión nunca lo abrió.
    born_with = [(name, STATUS_ACTIVE) for name in DEFAULT_METHOD_NAMES]

    assert _stored_methods(owner.tenant_id) == born_with
    assert _stored_methods(other_owner.tenant_id) == born_with
    own = {method["id"] for method in owner.get("/payment-methods/").data["results"]}
    foreign = {method["id"] for method in other_owner.get("/payment-methods/").data["results"]}
    assert len(own) == len(foreign) == 4
    assert own.isdisjoint(foreign)


def test_businesses_registered_before_get_their_payment_methods(
    owner: Actor, earlier_business: Actor
) -> None:
    assert _stored_methods(earlier_business.tenant_id) == []
    first, second = StringIO(), StringIO()

    call_command("prepare_payment_methods", stdout=first)
    call_command("prepare_payment_methods", stdout=second)

    born_with = [(name, STATUS_ACTIVE) for name in DEFAULT_METHOD_NAMES]
    assert _stored_methods(earlier_business.tenant_id) == born_with
    # El que ya las tenía no recibe otras.
    assert _stored_methods(owner.tenant_id) == born_with
    assert "4 formas de pago nuevas" in first.getvalue()
    assert "0 formas de pago nuevas" in second.getvalue()


def test_a_business_registered_before_still_gets_them_when_listing(
    earlier_business: Actor,
) -> None:
    listed = earlier_business.get("/payment-methods/").data["results"]

    assert [method["name"] for method in listed] == DEFAULT_METHOD_NAMES
    assert earlier_business.get("/payment-methods/").data["count"] == 4


@pytest.mark.parametrize("inactivated", [["Tarjeta"], DEFAULT_METHOD_NAMES])
def test_inactivated_payment_methods_are_never_brought_back(
    owner: Actor, inactivated: list[str]
) -> None:
    for method in owner.get("/payment-methods/").data["results"]:
        if method["name"] in inactivated:
            assert owner.delete(f"/payment-methods/{method['id']}/").status_code == 204
    as_the_owner_left_them = _stored_methods(owner.tenant_id)

    call_command("prepare_payment_methods", stdout=StringIO())
    listed = owner.get("/payment-methods/").data["results"]

    # Ni filas nuevas ni filas reactivadas: tampoco si el negocio las inactivó todas.
    assert _stored_methods(owner.tenant_id) == as_the_owner_left_them
    assert len(as_the_owner_left_them) == 4
    assert [method["name"] for method in listed] == [
        name for name in DEFAULT_METHOD_NAMES if name not in inactivated
    ]


# --- Venta a crédito ----------------------------------------------------------------


def _credit_customer(owner: Actor, rate: str = "0") -> str:
    response = owner.post(
        "/customers/", {"name": "Luis Pérez", "credit_enabled": True, "credit_rate": rate}
    )
    assert response.status_code == 201, response.data
    return str(response.data["id"])


CREDIT_TERMS = {"term_type_id": 1, "number_of_payments": 2, "frequency_id": 1, "rate": "10"}


def test_a_sale_on_credit_grants_the_credit_to_the_customer(seller: Actor) -> None:
    customer = _credit_customer(seller)
    notebook = _variant(seller, "CUA", "100.00")

    response = seller.post(
        "/sales/",
        {
            "customer_id": customer,
            "lines": [{"variant_id": notebook, "quantity": "3"}],
            "payments": [
                {"payment_method": _method(seller), "amount": "100.00"},
                {"payment_method": _method(seller, "Crédito"), "amount": "200.00"},
            ],
            "credit_terms": CREDIT_TERMS,
        },
    )

    assert response.status_code == 201, response.data
    credits = seller.get("/credits/", sale_id=response.data["id"]).data["results"]
    assert len(credits) == 1
    credit = credits[0]
    assert credit["concept"] == f"Venta {response.data['folio']}"
    assert (credit["amount"], credit["interest"], credit["total"]) == ("200.00", "20.00", "220.00")
    assert credit["customer_id"] == customer


def test_a_sale_on_credit_needs_customer_and_terms(seller: Actor) -> None:
    customer = _credit_customer(seller)
    notebook = _variant(seller, "CUA", "100.00")
    credit_payment = [{"payment_method": _method(seller, "Crédito"), "amount": "100.00"}]
    lines = [{"variant_id": notebook, "quantity": "1"}]

    anonymous = seller.post(
        "/sales/", {"lines": lines, "payments": credit_payment, "credit_terms": CREDIT_TERMS}
    )
    no_terms = seller.post(
        "/sales/", {"customer_id": customer, "lines": lines, "payments": credit_payment}
    )

    assert anonymous.status_code == 422
    assert no_terms.status_code == 422
    assert seller.get("/sales/").data["count"] == 0
    assert seller.get("/credits/").data["count"] == 0


def test_cancelling_a_sale_on_credit_cancels_its_credit(seller: Actor) -> None:
    customer = _credit_customer(seller)
    notebook = _variant(seller, "CUA", "100.00")
    sale = seller.post(
        "/sales/",
        {
            "customer_id": customer,
            "lines": [{"variant_id": notebook, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller, "Crédito"), "amount": "100.00"}],
            "credit_terms": CREDIT_TERMS,
        },
    ).data

    cancelled = seller.post(f"/sales/{sale['id']}/cancel/", {"reason": "Devolvió todo"})

    assert cancelled.status_code == 200, cancelled.data
    credit = seller.get("/credits/", sale_id=sale["id"]).data["results"][0]
    assert credit["state_id"] == 3
    assert credit["cancellation_reason"] == "Devolvió todo"


def _sale_on_credit(seller: Actor, customer: str, terms: dict[str, Any]) -> dict[str, Any]:
    """Tres cuadernos de cien pesos: cien al contado y doscientos a crédito."""
    return {
        "customer_id": customer,
        "lines": [{"variant_id": _variant(seller, "CUA", "100.00"), "quantity": "3"}],
        "payments": [
            {"payment_method": _method(seller), "amount": "100.00"},
            {"payment_method": _method(seller, "Crédito"), "amount": "200.00"},
        ],
        "credit_terms": terms,
    }


def _stored_credits(owner: Actor) -> int:
    return int(owner.get("/credits/").data["count"])


def test_a_sale_on_credit_charged_offline_grants_the_credit_from_the_day_it_was_charged(
    seller: Actor,
) -> None:
    customer = _credit_customer(seller)
    operation = _sale_operation(
        {
            **_sale_on_credit(seller, customer, CREDIT_TERMS),
            "occurred_at": "2026-01-10T23:30:00-06:00",
            "expected_total": "300.00",
        }
    )

    result = _upload(seller, operation)

    assert result["status"] == "accepted", result
    sale = seller.get(f"/sales/{operation['id']}/").data
    assert (sale["folio"], sale["total"], sale["paid_total"]) == ("A-000001", "300.00", "300.00")
    (credit,) = seller.get("/credits/", sale_id=operation["id"]).data["results"]
    assert (credit["customer_id"], credit["concept"]) == (customer, "Venta A-000001")
    assert (credit["amount"], credit["rate"], credit["interest"], credit["total"]) == (
        "200.00",
        "10.00",
        "20.00",
        "220.00",
    )
    # El crédito es del día en que se cobró, no del día en que la venta subió.
    assert credit["granted_at"] == "2026-01-10T23:30:00-06:00"
    assert [(row["due_date"], row["amount"]) for row in credit["schedule"]] == [
        ("2026-01-17", "110.00"),
        ("2026-01-24", "110.00"),
    ]


def test_a_deadline_on_the_day_of_the_sale_stands_when_the_sale_uploads_later(
    seller: Actor,
) -> None:
    customer = _credit_customer(seller)
    terms = {"term_type_id": 2, "deadline": "2026-01-10"}
    operation = _sale_operation(
        {**_sale_on_credit(seller, customer, terms), "occurred_at": "2026-01-10T10:00:00-06:00"}
    )

    result = _upload(seller, operation)

    assert result["status"] == "accepted", result
    (credit,) = seller.get("/credits/", sale_id=operation["id"]).data["results"]
    assert credit["schedule"] == [{"number": 1, "due_date": "2026-01-10", "amount": "200.00"}]


def test_a_sale_on_credit_charged_offline_needs_its_terms(seller: Actor) -> None:
    customer = _credit_customer(seller)
    payload = _sale_on_credit(seller, customer, CREDIT_TERMS)
    del payload["credit_terms"]

    result = _upload(seller, _sale_operation(payload))

    assert (result["status"], result["error"]["code"]) == ("rejected", "venta_invalida")
    assert _stored_sales(seller.tenant_id) == (0, 0)
    assert _stored_credits(seller) == 0


def test_a_sale_on_credit_over_the_limit_counts_the_interest(seller: Actor) -> None:
    customer = _credit_customer(seller)
    # Doscientos a crédito con 10 % son 220.00 de deuda.
    assert seller.patch(f"/customers/{customer}/", {"credit_limit": "219.99"}).status_code == 200
    payload = _sale_on_credit(seller, customer, CREDIT_TERMS)

    over = seller.post("/sales/", payload)
    assert seller.patch(f"/customers/{customer}/", {"credit_limit": "220"}).status_code == 200
    within = seller.post("/sales/", payload)

    assert (over.status_code, over.data["code"]) == (422, "limite_de_credito_excedido")
    assert within.status_code == 201, within.data
    assert (seller.get("/sales/").data["count"], _stored_credits(seller)) == (1, 1)


def test_only_who_configures_credit_changes_the_rate_of_a_sale(seller: Actor) -> None:
    customer = _credit_customer(seller, rate="5")
    cashier = testing.invite(seller, "cajero-credito@example.com", ROLE_CASHIER)
    _attach_device(cashier, seller, "B")
    sale = _sale_on_credit(seller, customer, CREDIT_TERMS)
    own_rate = {key: value for key, value in CREDIT_TERMS.items() if key != "rate"}

    changed = cashier.post("/sales/", sale)
    nothing_stored = (seller.get("/sales/").data["count"], _stored_credits(seller))
    without_rate = cashier.post("/sales/", {**sale, "credit_terms": own_rate})
    same_rate = cashier.post("/sales/", {**sale, "credit_terms": {**own_rate, "rate": "5.00"}})
    by_owner = seller.post("/sales/", sale)

    assert (changed.status_code, changed.data["code"]) == (403, "permission_denied")
    assert nothing_stored == (0, 0)
    assert [response.status_code for response in (without_rate, same_rate, by_owner)] == [
        201,
        201,
        201,
    ]
    rates = {
        credit["sale_id"]: (credit["rate"], credit["total"])
        for credit in seller.get("/credits/").data["results"]
    }
    assert rates == {
        without_rate.data["id"]: ("5.00", "210.00"),
        same_rate.data["id"]: ("5.00", "210.00"),
        by_owner.data["id"]: ("10.00", "220.00"),
    }


def test_a_cashier_cannot_change_the_rate_in_a_sale_charged_offline(seller: Actor) -> None:
    customer = _credit_customer(seller, rate="5")
    cashier = testing.invite(seller, "cajero-credito@example.com", ROLE_CASHIER)
    _attach_device(cashier, seller, "B")
    sale = _sale_on_credit(seller, customer, CREDIT_TERMS)
    own_rate = {key: value for key, value in CREDIT_TERMS.items() if key != "rate"}

    changed = _upload(cashier, _sale_operation(sale))
    nothing_stored = (_stored_sales(seller.tenant_id), _stored_credits(seller))
    accepted = _sale_operation({**sale, "credit_terms": own_rate})
    without_rate = _upload(cashier, accepted)

    assert (changed["status"], changed["error"]["code"]) == ("rejected", "permission_denied")
    assert nothing_stored == ((0, 0), 0)
    assert without_rate["status"] == "accepted", without_rate
    (credit,) = seller.get("/credits/", sale_id=accepted["id"]).data["results"]
    assert (credit["rate"], credit["total"]) == ("5.00", "210.00")


# --- Cliente VIP y consumo ----------------------------------------------------------


def test_a_vip_customer_gets_its_discount_on_lines_without_one(seller: Actor) -> None:
    customer = seller.post(
        "/customers/", {"name": "Marta VIP", "is_vip": True, "discount_rate": "10"}
    ).data
    notebook = _variant(seller, "CUA", "100.00", taxed=False)
    book = _variant(seller, "LIB", "50.00", taxed=False)

    response = seller.post(
        "/sales/",
        {
            "customer_id": customer["id"],
            "lines": [
                {"variant_id": notebook, "quantity": "2"},
                # Un descuento propio de la partida manda, aunque sea cero.
                {"variant_id": book, "quantity": "1", "discount": "0"},
            ],
            "payments": [{"payment_method": _method(seller), "amount": "230.00"}],
        },
    )

    assert response.status_code == 201, response.data
    assert [line["discount"] for line in response.data["lines"]] == ["20.00", "0.00"]
    assert (response.data["discount_total"], response.data["total"]) == ("20.00", "230.00")


def test_a_customer_without_vip_pays_full_price(seller: Actor) -> None:
    customer = seller.post("/customers/", {"name": "Sin VIP"}).data
    notebook = _variant(seller, "CUA", "100.00", taxed=False)

    response = seller.post(
        "/sales/",
        {
            "customer_id": customer["id"],
            "lines": [{"variant_id": notebook, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "100.00"}],
        },
    )

    assert response.status_code == 201, response.data
    assert response.data["total"] == "100.00"


def test_the_customer_summary_splits_cash_and_credit(seller: Actor) -> None:
    customer = _credit_customer(seller)
    notebook = _variant(seller, "CUA", "100.00", taxed=False)
    seller.post(
        "/sales/",
        {
            "customer_id": customer,
            "lines": [{"variant_id": notebook, "quantity": "3"}],
            "payments": [
                {"payment_method": _method(seller), "amount": "100.00"},
                {"payment_method": _method(seller, "Crédito"), "amount": "200.00"},
            ],
            "credit_terms": CREDIT_TERMS,
        },
    )
    cancelled = seller.post(
        "/sales/",
        {
            "customer_id": customer,
            "lines": [{"variant_id": notebook, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "100.00"}],
        },
    ).data
    seller.post(f"/sales/{cancelled['id']}/cancel/", {"reason": "Devolución"})
    direct = seller.post(
        "/credits/",
        {
            "customer_id": customer,
            "amount": "300.00",
            "concept": "Pedido especial",
            "term_type_id": 1,
            "number_of_payments": 1,
            "frequency_id": 1,
        },
    )
    assert direct.status_code == 201, direct.data

    summary = seller.get("/sales/customer-summary/", customer_id=customer)

    assert summary.status_code == 200, summary.data
    data = summary.data
    assert data["purchases"] == 1
    assert data["last_purchase_at"] is not None
    assert (data["cash"], data["credit"], data["total"]) == ("100.00", "500.00", "600.00")
    assert (data["credit_interest"], data["credit_paid"], data["balance"]) == (
        "20.00",
        "0.00",
        "520.00",
    )


def test_the_customer_summary_needs_an_existing_customer(seller: Actor) -> None:
    assert seller.get("/sales/customer-summary/").status_code == 400
    assert seller.get("/sales/customer-summary/", customer_id=str(uuid.uuid4())).status_code == 404


# --- Venta cobrada sin conexión -----------------------------------------------------

# La app la guarda en el dispositivo y la sube por `/sync/upload/`. Lleva lo que el
# dispositivo cobró: el precio de cada partida y el total.


def _sale_operation(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": str(uuid.uuid4()),
        "table": "ope_venta",
        "action": "create",
        "id": str(uuid.uuid7()),
        "payload": payload,
    }


def _upload(actor: Actor, operation: dict[str, Any]) -> dict[str, Any]:
    response = actor.post("/sync/upload/", {"operations": [operation]})
    assert response.status_code == 200, response.data
    (result,) = response.data["results"]
    return dict(result)


def _stored_sales(tenant_id: uuid.UUID) -> tuple[int, int]:
    """Cuántas ventas y cuántos eventos pendientes tiene el negocio en la base."""
    with acting_as(tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT (SELECT count(*) FROM ope.ope_venta),"
            " (SELECT count(*) FROM sis.sis_evento_pendiente)"
        )
        sales, events = cursor.fetchone()
    return sales, events


def test_a_sale_charged_offline_is_recorded_whole_with_its_folio(seller: Actor) -> None:
    notebook = _variant(seller, "CUA", "116.00")
    book = _variant(seller, "LIB", "50.00", taxed=False)
    cash, card = _method(seller), _method(seller, "Tarjeta")
    operation = _sale_operation(
        {
            "occurred_at": "2026-12-20T10:15:00-06:00",
            "expected_total": "282.00",
            "lines": [
                {"variant_id": notebook, "quantity": "2", "unit_price": "116.00"},
                {"variant_id": book, "quantity": "1", "unit_price": "50.00"},
            ],
            "payments": [
                {"payment_method": card, "amount": "200.00", "reference": "AUT-9"},
                {"payment_method": cash, "amount": "100.00"},
            ],
        }
    )

    result = _upload(seller, operation)

    assert result["status"] == "accepted", result
    sale = seller.get(f"/sales/{operation['id']}/").data
    assert sale["folio"] == "A-000001"
    assert sale["state_id"] == STATE_COMPLETED
    assert (sale["seller_id"], sale["branch_id"]) == (str(seller.user_id), str(seller.branch_id))
    assert sale["occurred_at"] == "2026-12-20T10:15:00-06:00"
    assert (sale["subtotal"], sale["tax_total"], sale["total"]) == ("250.00", "32.00", "282.00")
    assert (sale["paid_total"], sale["change"]) == ("300.00", "18.00")
    assert [(line["unit_price"], line["total"]) for line in sale["lines"]] == [
        ("116.00", "232.00"),
        ("50.00", "50.00"),
    ]
    assert [
        (payment["payment_method_name"], payment["amount"]) for payment in sale["payments"]
    ] == [
        ("Tarjeta", "200.00"),
        ("Efectivo", "100.00"),
    ]
    with acting_as(seller.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_tipo_evento_fk, id_estado_evento_fk, id_registro_origen::text"
            " FROM sis.sis_evento_pendiente"
        )
        assert cursor.fetchall() == [
            (EVENT_TYPE_IDS[SALE_COMPLETED], EVENT_PENDING, operation["id"])
        ]


def test_resending_a_sale_charged_offline_does_not_duplicate_it(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    operation = _sale_operation(
        {
            "expected_total": "10.00",
            "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "10.00"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        }
    )

    first = _upload(seller, operation)
    again = _upload(seller, operation)
    # La misma venta con otra llave tampoco entra dos veces: su identificador ya existe.
    other_key = _upload(seller, {**operation, "key": str(uuid.uuid4())})

    assert first["status"] == again["status"] == "accepted"
    assert (other_key["status"], other_key["error"]["code"]) == ("rejected", "datos_invalidos")
    assert list(other_key["error"]["fields"]) == ["id"]
    assert _stored_sales(seller.tenant_id) == (1, 1)
    assert seller.get(f"/sales/{operation['id']}/").data["folio"] == "A-000001"


def test_a_sale_charged_offline_needs_a_device(owner: Actor) -> None:
    variant = _variant(owner, "CUA", "10.00", taxed=False)
    operation = _sale_operation(
        {
            "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "10.00"}],
            "payments": [{"payment_method": _method(owner), "amount": "10.00"}],
        }
    )

    result = _upload(owner, operation)

    assert (result["status"], result["error"]["code"]) == ("rejected", "dispositivo_requerido")
    assert _stored_sales(owner.tenant_id) == (0, 0)


def test_a_sale_charged_offline_needs_the_permission_to_sell(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    method = _method(seller)
    viewer = testing.invite(seller, "consulta-venta@example.com", ROLE_VIEWER)
    _attach_device(viewer, seller, "V")

    result = _upload(
        viewer,
        _sale_operation(
            {
                "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "1.00"}],
                "payments": [{"payment_method": method, "amount": "1.00"}],
            }
        ),
    )

    assert (result["status"], result["error"]["code"]) == ("rejected", "permission_denied")
    assert _stored_sales(seller.tenant_id) == (0, 0)


def test_a_cashier_cannot_upload_a_sale_of_another_branch(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    north = seller.post("/branches/", {"name": "Norte", "code": "NTE", "time_zone_id": 1}).data
    roles = seller.get("/roles/").data["results"]
    cashier_role = next(role["id"] for role in roles if role["name"] == ROLE_CASHIER)
    seller.post(
        "/invitations/",
        {"email": "norte-venta@example.com", "role": cashier_role, "branch_id": north["id"]},
    )
    cashier = testing.login("norte-venta@example.com")
    _attach_device(cashier, seller, "C")

    result = _upload(
        cashier,
        _sale_operation(
            {
                "lines": [{"variant_id": variant, "quantity": "1"}],
                "payments": [{"payment_method": _method(cashier), "amount": "10.00"}],
            }
        ),
    )

    assert (result["status"], result["error"]["code"]) == ("rejected", "sucursal_no_permitida")
    assert _stored_sales(seller.tenant_id) == (0, 0)


def test_a_sale_charged_offline_never_reaches_another_business(
    seller: Actor, other_owner: Actor
) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    customer = seller.post("/customers/", {"name": "Cliente ajeno"}).data
    accepted = _sale_operation(
        {
            "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "10.00"}],
            "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
        }
    )
    assert _upload(seller, accepted)["status"] == "accepted"
    _attach_device(other_owner, other_owner)
    own_variant = _variant(other_owner, "PROPIO", "10.00", taxed=False)
    own_line = {"variant_id": own_variant, "quantity": "1", "unit_price": "10.00"}
    own_payment = {"payment_method": _method(other_owner), "amount": "10.00"}

    foreign_variant = _upload(
        other_owner,
        _sale_operation(
            {"lines": [{**own_line, "variant_id": variant}], "payments": [own_payment]}
        ),
    )
    foreign_method = _upload(
        other_owner,
        _sale_operation(
            {
                "lines": [own_line],
                "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
            }
        ),
    )
    foreign_customer = _upload(
        other_owner,
        _sale_operation(
            {"customer_id": customer["id"], "lines": [own_line], "payments": [own_payment]}
        ),
    )

    assert foreign_variant["error"]["code"] == "no_encontrado"
    assert foreign_method["error"]["code"] == "datos_invalidos"
    assert foreign_customer["error"]["code"] == "no_encontrado"
    assert other_owner.get(f"/sales/{accepted['id']}/").status_code == 404
    assert _stored_sales(other_owner.tenant_id) == (0, 0)
    assert _stored_sales(seller.tenant_id) == (1, 1)


def test_a_sale_charged_offline_keeps_the_price_the_device_charged(seller: Actor) -> None:
    notebook = _variant(seller, "CUA", "116.00")
    book = _variant(seller, "LIB", "50.00", taxed=False)
    # El catálogo cambió después del cobro: uno subió y el otro bajó.
    seller.patch(f"/variants/{notebook}/", {"price": "232.00"})
    seller.patch(f"/variants/{book}/", {"price": "40.00"})
    operation = _sale_operation(
        {
            "expected_total": "166.00",
            "lines": [
                {"variant_id": notebook, "quantity": "1", "unit_price": "116.00"},
                {"variant_id": book, "quantity": "1", "unit_price": "50.00"},
            ],
            "payments": [{"payment_method": _method(seller, "Tarjeta"), "amount": "166.00"}],
        }
    )

    result = _upload(seller, operation)

    assert result["status"] == "accepted", result
    sale = seller.get(f"/sales/{operation['id']}/").data
    assert (sale["subtotal"], sale["tax_total"], sale["total"]) == ("150.00", "16.00", "166.00")
    assert (sale["paid_total"], sale["change"]) == ("166.00", "0.00")
    assert [(line["unit_price"], line["tax"], line["total"]) for line in sale["lines"]] == [
        ("116.00", "16.00", "116.00"),
        ("50.00", "0.00", "50.00"),
    ]


def test_a_line_without_the_device_price_takes_the_one_in_the_catalog(seller: Actor) -> None:
    notebook = _variant(seller, "CUA", "100.00", taxed=False)
    book = _variant(seller, "LIB", "50.00", taxed=False)
    seller.patch(f"/variants/{notebook}/", {"price": "120.00"})
    seller.patch(f"/variants/{book}/", {"price": "60.00"})
    operation = _sale_operation(
        {
            "lines": [
                {"variant_id": notebook, "quantity": "1", "unit_price": "100.00"},
                {"variant_id": book, "quantity": "1"},
            ],
            "payments": [{"payment_method": _method(seller), "amount": "160.00"}],
        }
    )

    assert _upload(seller, operation)["status"] == "accepted"

    sale = seller.get(f"/sales/{operation['id']}/").data
    assert [line["unit_price"] for line in sale["lines"]] == ["100.00", "60.00"]
    assert sale["total"] == "160.00"


def test_the_discount_the_device_applied_stands_after_the_customer_changes(
    seller: Actor,
) -> None:
    customer = seller.post(
        "/customers/", {"name": "Marta VIP", "is_vip": True, "discount_rate": "10"}
    ).data
    variant = _variant(seller, "CUA", "100.00", taxed=False)
    seller.patch(f"/customers/{customer['id']}/", {"discount_rate": "20"})
    operation = _sale_operation(
        {
            "customer_id": customer["id"],
            "expected_total": "90.00",
            "lines": [
                {
                    "variant_id": variant,
                    "quantity": "1",
                    "unit_price": "100.00",
                    "discount": "10.00",
                }
            ],
            "payments": [{"payment_method": _method(seller), "amount": "90.00"}],
        }
    )

    assert _upload(seller, operation)["status"] == "accepted"

    sale = seller.get(f"/sales/{operation['id']}/").data
    assert (sale["discount_total"], sale["total"]) == ("10.00", "90.00")


def test_a_sale_charged_offline_is_rejected_when_its_tax_changed(seller: Actor) -> None:
    seller.put("/properties/precios_incluyen_impuesto/", {"value": "no"})
    variant = _variant(seller, "CUA", "100.00")
    # El dispositivo cobró 116.00 con el IVA de 16 %; la tasa cambió antes de subir.
    (tax,) = seller.get("/taxes/").data["results"]
    assert seller.patch(f"/taxes/{tax['id']}/", {"rate": "8"}).status_code == 200
    operation = _sale_operation(
        {
            "expected_total": "116.00",
            "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "100.00"}],
            "payments": [{"payment_method": _method(seller), "amount": "200.00"}],
        }
    )

    result = _upload(seller, operation)
    again = _upload(seller, operation)

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "total_distinto"
    assert result["error"]["data"] == {"total": "108.00", "expected_total": "116.00"}
    assert again["error"]["code"] == "total_distinto", "El rechazo se recuerda"
    assert _stored_sales(seller.tenant_id) == (0, 0)


def test_a_sale_is_never_recorded_with_another_total_in_silence(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "100.00", taxed=False)
    seller.patch(f"/variants/{variant}/", {"price": "120.00"})
    # Sin el precio del dispositivo se toma el del catálogo, y el efectivo alcanzaría.
    operation = _sale_operation(
        {
            "expected_total": "100.00",
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller), "amount": "200.00"}],
        }
    )

    result = _upload(seller, operation)

    assert (result["status"], result["error"]["code"]) == ("rejected", "total_distinto")
    assert _stored_sales(seller.tenant_id) == (0, 0)


def test_a_total_that_differs_is_reported_before_the_payments(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "100.00", taxed=False)
    seller.patch(f"/variants/{variant}/", {"price": "120.00"})
    operation = _sale_operation(
        {
            "expected_total": "100.00",
            "lines": [{"variant_id": variant, "quantity": "1"}],
            "payments": [{"payment_method": _method(seller, "Tarjeta"), "amount": "100.00"}],
        }
    )

    result = _upload(seller, operation)

    assert result["error"]["code"] == "total_distinto", "No `pago_insuficiente`"


def test_a_direct_sale_never_takes_the_price_the_client_sends(seller: Actor) -> None:
    variant = _variant(seller, "CUA", "100.00", taxed=False)
    seller.patch(f"/variants/{variant}/", {"price": "120.00"})
    lines = [{"variant_id": variant, "quantity": "1", "unit_price": "100.00"}]
    cash = {"payment_method": _method(seller), "amount": "200.00"}

    charged = seller.post("/sales/", {"lines": lines, "payments": [cash]})
    # Con el total que cobró el cliente, la diferencia sale a la vista y nada se registra.
    differs = seller.post(
        "/sales/", {"expected_total": "100.00", "lines": lines, "payments": [cash]}
    )
    matches = seller.post(
        "/sales/", {"expected_total": "120.00", "lines": lines, "payments": [cash]}
    )

    assert charged.status_code == 201, charged.data
    assert (charged.data["lines"][0]["unit_price"], charged.data["total"]) == ("120.00", "120.00")
    assert differs.status_code == 422
    assert differs.data["code"] == "total_distinto"
    assert differs.data["data"] == {"total": "120.00", "expected_total": "100.00"}
    assert matches.status_code == 201, matches.data
    assert matches.data["total"] == "120.00"
    assert "expected_total" not in matches.data
    assert _stored_sales(seller.tenant_id) == (2, 2)


@pytest.mark.parametrize(
    "change",
    [
        {"lines": [{"unit_price": "-0.01"}]},
        {"lines": [{"unit_price": "10.001"}]},
        {"expected_total": "-1.00"},
    ],
)
def test_the_amounts_of_the_device_are_validated(seller: Actor, change: dict[str, Any]) -> None:
    variant = _variant(seller, "CUA", "10.00", taxed=False)
    payload: dict[str, Any] = {
        "lines": [{"variant_id": variant, "quantity": "1", "unit_price": "10.00"}],
        "payments": [{"payment_method": _method(seller), "amount": "10.00"}],
    }
    if "lines" in change:
        payload["lines"] = [{**payload["lines"][0], **change["lines"][0]}]
    else:
        payload.update(change)

    result = _upload(seller, _sale_operation(payload))

    assert (result["status"], result["error"]["code"]) == ("rejected", "datos_invalidos")
    assert _stored_sales(seller.tenant_id) == (0, 0)
