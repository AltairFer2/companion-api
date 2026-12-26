"""Clientes: su teléfono y su correo van cifrados."""

import uuid
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection

from common import rotation, testing
from common.permissions import ROLE_CASHIER, ROLE_VIEWER, ROLE_WAREHOUSE
from common.testing import Actor, acting_as

pytestmark = pytest.mark.django_db

ANA = {"name": "Ana López", "phone": "+52 55 1234 5678", "email": "Ana@Example.com"}


def test_a_customer_is_created_and_read_back_in_clear(owner: Actor) -> None:
    created = owner.post("/customers/", ANA)

    assert created.status_code == 201, created.data
    assert created.data["phone"] == "+525512345678"
    assert created.data["email"] == "ana@example.com"
    assert created.data["accepts_whatsapp"] is False
    assert created.data["accepted_whatsapp_at"] is None
    assert owner.get(f"/customers/{created.data['id']}/").data["phone"] == "+525512345678"


def test_phone_and_email_are_never_stored_in_clear(owner: Actor) -> None:
    customer = owner.post("/customers/", ANA).data

    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT telefono_cifrado, correo_cifrado, telefono_huella, id_llave_cifrado_fk "
            "FROM ope.ope_cliente_contacto WHERE id_cliente_fk = %s",
            [customer["id"]],
        )
        phone, email, fingerprint, key_id = cursor.fetchone()
        cursor.execute(
            "SELECT valores::text FROM aud.aud_bitacora "
            "WHERE tabla IN ('ope_cliente', 'ope_cliente_contacto') "
            "AND valores ->> 'id_cliente_fk' = %s OR id_registro = %s",
            [customer["id"], customer["id"]],
        )
        logged = " ".join(row[0] for row in cursor.fetchall())

    assert b"5512345678" not in bytes(phone)
    assert b"ana@example.com" not in bytes(email)
    assert len(bytes(fingerprint)) == 32
    assert key_id is not None
    assert "5512345678" not in logged
    assert "ana@example.com" not in logged


def test_customers_are_found_by_name_or_by_exact_phone(owner: Actor) -> None:
    owner.post("/customers/", ANA)
    owner.post("/customers/", {"name": "Beto Ruiz", "phone": "5587654321"})

    by_name = owner.get("/customers/", search="ana").data["results"]
    by_phone = owner.get("/customers/", phone="(55) 8765-4321").data["results"]
    partial = owner.get("/customers/", phone="8765").data["results"]

    assert [customer["name"] for customer in by_name] == ["Ana López"]
    # El teléfono se normaliza antes de buscar; como va cifrado, solo hay coincidencia exacta.
    assert [customer["name"] for customer in by_phone] == ["Beto Ruiz"]
    assert partial == []


def test_whatsapp_consent_records_when_it_was_given(owner: Actor) -> None:
    customer = owner.post("/customers/", {**ANA, "accepts_whatsapp": True}).data
    assert customer["accepted_whatsapp_at"] is not None

    withdrawn = owner.patch(f"/customers/{customer['id']}/", {"accepts_whatsapp": False})
    renamed = owner.patch(f"/customers/{customer['id']}/", {"name": "Ana L."})

    assert withdrawn.data["accepted_whatsapp_at"] is None
    assert renamed.data["phone"] == "+525512345678"
    assert renamed.data["accepts_whatsapp"] is False


def test_customers_with_credit_can_be_listed_apart(owner: Actor) -> None:
    owner.post("/customers/", {"name": "Con crédito", "credit_enabled": True})
    owner.post("/customers/", {"name": "De contado"})

    with_credit = owner.get("/customers/", credit_enabled="true").data["results"]

    assert [customer["name"] for customer in with_credit] == ["Con crédito"]


def test_a_cashier_edits_a_customer_but_not_its_credit(owner: Actor) -> None:
    customer = owner.post("/customers/", ANA).data
    cashier = testing.invite(owner, "caja@example.com", ROLE_CASHIER)

    renamed = cashier.patch(f"/customers/{customer['id']}/", {"name": "Ana L."})
    granted = cashier.patch(f"/customers/{customer['id']}/", {"credit_enabled": True})

    assert renamed.status_code == 200, renamed.data
    assert granted.status_code == 403
    for change in ({"credit_rate": "5"}, {"is_vip": True}, {"is_vip": True, "discount_rate": "5"}):
        assert cashier.patch(f"/customers/{customer['id']}/", change).status_code == 403


def test_each_customer_keeps_its_rate_and_its_vip_discount(owner: Actor) -> None:
    created = owner.post(
        "/customers/",
        {
            "name": "Ana",
            "credit_enabled": True,
            "credit_rate": "8",
            "is_vip": True,
            "discount_rate": "10",
        },
    )

    assert created.status_code == 201, created.data
    assert (created.data["credit_rate"], created.data["discount_rate"]) == ("8.00", "10.00")
    assert created.data["is_vip"] is True


def test_removing_the_vip_also_removes_its_discount(owner: Actor) -> None:
    customer = owner.post(
        "/customers/", {"name": "Ana", "is_vip": True, "discount_rate": "15"}
    ).data

    changed = owner.patch(f"/customers/{customer['id']}/", {"is_vip": False})

    assert changed.status_code == 200, changed.data
    assert (changed.data["is_vip"], changed.data["discount_rate"]) == (False, "0.00")


def test_sensitive_data_can_be_changed_and_cleared(owner: Actor) -> None:
    customer = owner.post("/customers/", ANA).data

    changed = owner.patch(f"/customers/{customer['id']}/", {"phone": "5511112222", "email": ""})

    assert changed.status_code == 200, changed.data
    assert changed.data["phone"] == "+525511112222"
    assert changed.data["email"] is None
    assert owner.get("/customers/", phone="5511112222").data["count"] == 1
    assert owner.get("/customers/", phone="+52 55 1234 5678").data["count"] == 0


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "X", "phone": "123"},
        {"name": "X", "email": "no-es-correo"},
        {"name": "X", "credit_limit": "-1"},
        {"name": "X", "credit_rate": "1.99"},
        {"name": "X", "credit_rate": "30.01"},
        {"name": "X", "is_vip": True, "discount_rate": "4.99"},
        {"name": "X", "is_vip": True, "discount_rate": "50.01"},
        {"name": "X", "discount_rate": "10"},
    ],
)
def test_invalid_customers_are_rejected(owner: Actor, body: dict[str, object]) -> None:
    response = owner.post("/customers/", body)

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_customers_survive_a_key_rotation(owner: Actor) -> None:
    customer = owner.post("/customers/", ANA).data

    rotation.rotate()

    after = owner.get(f"/customers/{customer['id']}/").data
    assert (after["phone"], after["email"]) == ("+525512345678", "ana@example.com")
    assert after["version"] == customer["version"]
    assert owner.get("/customers/", phone="+525512345678").data["count"] == 1


@pytest.mark.parametrize(
    ("role", "can_view", "can_manage"),
    [(ROLE_CASHIER, True, True), (ROLE_VIEWER, True, False), (ROLE_WAREHOUSE, False, False)],
)
def test_permissions_by_role(owner: Actor, role: str, can_view: bool, can_manage: bool) -> None:
    member = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", role)

    assert member.get("/customers/").status_code == (200 if can_view else 403)
    assert member.post("/customers/", ANA).status_code == (201 if can_manage else 403)


def test_one_business_never_reaches_the_customers_of_another(
    owner: Actor, other_owner: Actor
) -> None:
    customer = owner.post("/customers/", ANA).data

    assert other_owner.get("/customers/").data["count"] == 0
    assert other_owner.get("/customers/", phone=ANA["phone"]).data["count"] == 0
    assert other_owner.get(f"/customers/{customer['id']}/").status_code == 404
    assert other_owner.patch(f"/customers/{customer['id']}/", {"name": "X"}).status_code == 404
    with acting_as(other_owner.tenant_id), connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM ope.ope_cliente")
        assert cursor.fetchone() == (0,)


# --- Importación desde otro sistema ----------------------------------------------

CUSTOMERS_CSV = (
    "Cliente,Celular,Correo,Límite de crédito\n"
    "Ana López,55 1234 5678,ana@example.com,500\n"
    "Beto Ruiz,,,\n"
).encode()


def _customers_by_name(actor: Actor) -> dict[str, dict[str, object]]:
    results = actor.get("/customers/", page_size=100).data["results"]
    return {customer["name"]: customer for customer in results}


def test_import_creates_customers_and_turns_on_their_credit(owner: Actor) -> None:
    response = testing.import_file(owner, "customers", CUSTOMERS_CSV, confirm=True)

    assert response.status_code == 200, response.data
    assert response.data["totals"] == {"created": 2, "updated": 0, "failed": 0}
    customers = _customers_by_name(owner)
    assert customers["Ana López"]["phone"] == "+525512345678"
    assert customers["Ana López"]["credit_enabled"] is True
    assert customers["Ana López"]["credit_limit"] == "500.00"
    assert customers["Beto Ruiz"]["credit_enabled"] is False


def test_importing_again_finds_the_customer_by_phone(owner: Actor) -> None:
    testing.import_file(owner, "customers", CUSTOMERS_CSV, confirm=True)
    renamed = "Nombre,Teléfono\nAna López Pérez,55 1234 5678\n".encode()

    response = testing.import_file(owner, "customers", renamed, confirm=True)

    assert response.data["totals"] == {"created": 0, "updated": 1, "failed": 0}
    customers = _customers_by_name(owner)
    assert "Ana López Pérez" in customers
    assert "Ana López" not in customers


def test_import_reports_a_bad_phone_and_keeps_the_others(owner: Actor) -> None:
    content = "Nombre,Teléfono\nCarla,123\nDiego,5598765432\n".encode()

    response = testing.import_file(owner, "customers", content, confirm=True)

    failed, created = response.data["rows"]
    assert failed["action"] == "failed"
    assert failed["message"].startswith("Teléfono:")
    assert created["action"] == "created"
    assert set(_customers_by_name(owner)) == {"Diego"}


def test_a_cashier_imports_customers_but_not_their_credit(owner: Actor) -> None:
    cashier = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", ROLE_CASHIER)

    response = testing.import_file(cashier, "customers", CUSTOMERS_CSV, confirm=True)

    ana, beto = response.data["rows"]
    assert ana["action"] == "failed"
    assert "crédito" in ana["message"]
    assert beto["action"] == "created"


def test_a_viewer_cannot_import_customers(owner: Actor) -> None:
    viewer = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", ROLE_VIEWER)

    assert testing.import_file(viewer, "customers", CUSTOMERS_CSV).status_code == 403


# --- Lada de los teléfonos ya guardados ---------------------------------------------


def _store_phone_without_code(owner: Actor, name: str) -> str:
    """Un teléfono como lo guardaba la API antes de agregar la lada de México."""
    return str(owner.post("/customers/", {"name": name, "phone": "+5512345678"}).data["id"])


def _fix_phone_codes(*options: str) -> str:
    output = StringIO()
    call_command("fix_phone_codes", *options, stdout=output)
    return output.getvalue()


def test_counting_phones_without_country_code_changes_nothing(
    owner: Actor, other_owner: Actor
) -> None:
    customer = _store_phone_without_code(owner, "Ana")
    _store_phone_without_code(other_owner, "Eva")
    owner.post("/customers/", {"name": "Beto", "phone": "5587654321"})
    before = owner.get(f"/customers/{customer}/").data

    output = _fix_phone_codes()

    assert "2 de 3 teléfonos sin lada" in output
    assert "12345678" not in output
    assert owner.get(f"/customers/{customer}/").data == before
    assert "2 de 3" in _fix_phone_codes(), "Contar no corrige"


def test_confirming_adds_the_code_only_where_it_is_missing(owner: Actor) -> None:
    customer = _store_phone_without_code(owner, "Ana")
    abroad = owner.post("/customers/", {"name": "Joe", "phone": "+14155552671"}).data["id"]

    assert "1 de 2 teléfonos corregidos" in _fix_phone_codes("--confirmar")

    assert owner.get(f"/customers/{customer}/").data["phone"] == "+525512345678"
    assert owner.get(f"/customers/{abroad}/").data["phone"] == "+14155552671"
    found = owner.get("/customers/", phone="5512345678").data["results"]
    assert [row["id"] for row in found] == [customer], "La huella de búsqueda también cambia"
    assert "0 de 2" in _fix_phone_codes("--confirmar")
