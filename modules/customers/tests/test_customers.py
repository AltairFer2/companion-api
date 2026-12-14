"""Clientes: su teléfono y su correo van cifrados."""

import uuid

import pytest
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
            "FROM ope.ope_cliente WHERE id_cliente_pk = %s",
            [customer["id"]],
        )
        phone, email, fingerprint, key_id = cursor.fetchone()
        cursor.execute(
            "SELECT valores::text FROM aud.aud_bitacora "
            "WHERE tabla = 'ope_cliente' AND id_registro = %s",
            [customer["id"]],
        )
        logged = cursor.fetchone()[0]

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


def test_sensitive_data_can_be_changed_and_cleared(owner: Actor) -> None:
    customer = owner.post("/customers/", ANA).data

    changed = owner.patch(f"/customers/{customer['id']}/", {"phone": "5511112222", "email": ""})

    assert changed.status_code == 200, changed.data
    assert changed.data["phone"] == "+5511112222"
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
    ],
)
def test_invalid_customers_are_rejected(owner: Actor, body: dict[str, str]) -> None:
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
