"""Roles, invitaciones, dispositivos y PIN de cajeros."""

import uuid
from typing import Any

import pytest
from django.db import connection

from common import testing
from common.permissions import ROLE_ADMIN, ROLE_CASHIER, ROLE_OWNER, SYSTEM_ROLES
from common.testing import Actor

pytestmark = pytest.mark.django_db


def _role_id(actor: Actor, name: str) -> str:
    roles = actor.get("/roles/").data["results"]
    return str(next(role["id"] for role in roles if role["name"] == name))


def _enroll(owner: Actor, series: str = "A") -> dict[str, Any]:
    response = owner.post(
        "/devices/",
        {
            "name": "Caja 1",
            "branch_id": str(owner.branch_id),
            "platform": "android",
            "series": series,
        },
    )
    assert response.status_code == 201, response.data
    return dict(response.data)


# --- Roles -----------------------------------------------------------------------


def test_every_business_starts_with_the_six_roles(owner: Actor) -> None:
    roles = owner.get("/roles/").data["results"]

    assert {role["name"] for role in roles} == set(SYSTEM_ROLES)
    assert all(role["is_system"] for role in roles)
    cashier = next(role for role in roles if role["name"] == ROLE_CASHIER)
    assert "acceso.usuario.crear" not in cashier["permissions"]


def test_system_roles_cannot_be_changed(owner: Actor) -> None:
    role_id = _role_id(owner, ROLE_CASHIER)

    edited = owner.patch(f"/roles/{role_id}/", {"name": "Otro"})
    removed = owner.delete(f"/roles/{role_id}/")

    assert edited.status_code == removed.status_code == 422
    assert edited.data["code"] == "rol_de_sistema"


def test_a_custom_role_gets_exactly_its_permissions(owner: Actor) -> None:
    created = owner.post(
        "/roles/",
        {"name": "Supervisor", "permission_keys": ["organizacion.sucursal.ver", "acceso.rol.ver"]},
    )
    assert created.status_code == 201, created.data
    assert created.data["permissions"] == ["acceso.rol.ver", "organizacion.sucursal.ver"]
    assert created.data["is_system"] is False

    member = testing.invite(owner, "supervisor@example.com", "Supervisor")
    assert member.get("/branches/").status_code == 200
    assert (
        member.post("/branches/", {"name": "X", "code": "X", "time_zone_id": 1}).status_code == 403
    )

    # Quitarle un permiso al rol surte efecto en la siguiente petición.
    narrowed = owner.patch(f"/roles/{created.data['id']}/", {"permission_keys": ["acceso.rol.ver"]})
    assert narrowed.data["permissions"] == ["acceso.rol.ver"]
    assert member.get("/branches/").status_code == 403

    in_use = owner.delete(f"/roles/{created.data['id']}/")
    assert in_use.status_code == 422
    assert in_use.data["code"] == "rol_en_uso"


def test_unknown_permission_keys_are_rejected(owner: Actor) -> None:
    response = owner.post(
        "/roles/", {"name": "Raro", "permission_keys": ["catalogo.producto.borrar"]}
    )

    assert response.status_code == 422
    assert owner.get("/roles/").data["count"] == len(SYSTEM_ROLES)


def test_permission_catalog_lists_only_spanish_keys_without_delete(owner: Actor) -> None:
    permissions = owner.get("/permissions/").data

    assert permissions
    assert all(item["key"].count(".") == 2 for item in permissions)
    assert not [item for item in permissions if item["action"] in ("borrar", "eliminar", "delete")]


# --- Invitaciones y usuarios ------------------------------------------------------


def test_an_invited_person_joins_with_the_invited_role(owner: Actor) -> None:
    admin = testing.invite(owner, "admin@example.com", ROLE_ADMIN)

    assert admin.tenant_id == owner.tenant_id
    assert admin.summary["role"]["name"] == ROLE_ADMIN
    assert admin.summary["is_owner"] is False
    assert owner.get("/invitations/").data["count"] == 0
    members = owner.get("/members/").data["results"]
    assert {member["email"] for member in members} == {owner.email, "admin@example.com"}


def test_the_owner_role_is_never_given_by_invitation(owner: Actor) -> None:
    response = owner.post(
        "/invitations/", {"email": "otro@example.com", "role": _role_id(owner, ROLE_OWNER)}
    )

    assert response.status_code == 422
    assert response.data["code"] == "propietario_protegido"


def test_inviting_a_member_again_is_a_conflict(owner: Actor) -> None:
    testing.invite(owner, "admin@example.com", ROLE_ADMIN)

    response = owner.post(
        "/invitations/", {"email": "Admin@Example.com", "role": _role_id(owner, ROLE_CASHIER)}
    )

    assert response.status_code == 409
    assert response.data["code"] == "ya_es_miembro"


def test_a_cancelled_invitation_no_longer_lets_anyone_in(owner: Actor) -> None:
    invitation = owner.post(
        "/invitations/", {"email": "tarde@example.com", "role": _role_id(owner, ROLE_CASHIER)}
    ).data

    assert owner.delete(f"/invitations/{invitation['id']}/").status_code == 204

    assert testing.exchange("tarde@example.com").data["code"] == "registro_requerido"


def test_an_invitation_restricted_to_a_branch_limits_the_member(owner: Actor) -> None:
    response = owner.post(
        "/invitations/",
        {
            "email": "caja@example.com",
            "role": _role_id(owner, ROLE_CASHIER),
            "branch_id": str(owner.branch_id),
        },
    )
    assert response.status_code == 201, response.data

    cashier = testing.login("caja@example.com")

    assert cashier.summary["all_branches"] is False
    assert [branch["id"] for branch in cashier.summary["branches"]] == [str(owner.branch_id)]


def test_members_cannot_be_created_directly(owner: Actor) -> None:
    response = owner.post("/members/", {"role": _role_id(owner, ROLE_ADMIN)})

    assert response.status_code == 405
    assert response.data["code"] == "usa_una_invitacion"


def test_only_the_owner_can_touch_the_owner(owner: Actor) -> None:
    admin = testing.invite(owner, "admin@example.com", ROLE_ADMIN)
    members = admin.get("/members/").data["results"]
    owner_membership = next(member for member in members if member["is_owner"])

    demoted = admin.patch(
        f"/members/{owner_membership['id']}/", {"role": _role_id(admin, ROLE_CASHIER)}
    )
    revoked = owner.delete(f"/members/{owner_membership['id']}/")

    assert demoted.status_code == 422
    assert demoted.data["code"] == "propietario_protegido"
    assert revoked.status_code == 422


def test_members_of_another_business_are_never_listed(owner: Actor, other_owner: Actor) -> None:
    testing.invite(other_owner, owner.email, ROLE_ADMIN)
    back_home = testing.login(owner.email, tenant_id=str(owner.tenant_id))

    members = back_home.get("/members/").data["results"]

    assert [member["email"] for member in members] == [owner.email]


def test_emails_are_stored_encrypted(owner: Actor) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT correo_cifrado, correo_huella, id_llave_cifrado_fk FROM sis.sis_usuario "
            "WHERE id_usuario_pk = %s",
            [owner.user_id],
        )
        sealed, fingerprint, key_id = cursor.fetchone()

    assert owner.email.encode() not in bytes(sealed)
    assert len(bytes(fingerprint)) == 32
    assert key_id is not None


# --- Dispositivos y PIN -----------------------------------------------------------


def test_the_device_credential_is_shown_only_once(owner: Actor) -> None:
    device = _enroll(owner)

    assert device["credential"]
    assert device["platform_id"] == 1
    assert owner.get(f"/devices/{device['id']}/").data["credential"] is None
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT hash_credencial FROM sis.sis_dispositivo_credencial "
            "WHERE id_dispositivo_fk = %s",
            [device["id"]],
        )
        assert device["credential"] not in str(cursor.fetchone()[0])


def test_a_series_is_unique_within_the_business(owner: Actor, other_owner: Actor) -> None:
    _enroll(owner, "A")

    again = owner.post(
        "/devices/",
        {"name": "Caja 2", "branch_id": str(owner.branch_id), "platform": "windows", "series": "A"},
    )

    assert again.status_code == 409
    assert _enroll(other_owner, "A")["series"] == "A"


def test_a_device_cannot_be_enrolled_in_a_branch_of_another_business(
    owner: Actor, other_owner: Actor
) -> None:
    response = owner.post(
        "/devices/",
        {
            "name": "Caja",
            "branch_id": str(other_owner.branch_id),
            "platform": "android",
            "series": "Z",
        },
    )

    assert response.status_code == 404


def test_a_session_can_be_attached_to_an_enrolled_device(owner: Actor) -> None:
    device = _enroll(owner)

    wrong = owner.post(
        "/auth/device/", {"device_id": device["id"], "device_credential": "equivocada"}
    )
    attached = owner.post(
        "/auth/device/", {"device_id": device["id"], "device_credential": device["credential"]}
    )

    assert wrong.status_code == 401
    assert attached.status_code == 200
    assert attached.data["summary"]["device"]["series"] == "A"
    owner.use(attached.data)
    assert owner.get("/auth/me/").data["device"]["id"] == device["id"]

    # Revocar el dispositivo cierra de inmediato las sesiones ligadas a él.
    other_session = testing.login(owner.email)
    assert other_session.delete(f"/devices/{device['id']}/").status_code == 204
    assert owner.get("/auth/me/").status_code == 401


def test_attaching_a_session_marks_when_the_device_was_last_seen(owner: Actor) -> None:
    device = _enroll(owner)
    credentials = {"device_id": device["id"], "device_credential": device["credential"]}
    assert owner.get(f"/devices/{device['id']}/").data["last_seen_at"] is None

    # Una credencial equivocada no cuenta como conexión del dispositivo.
    owner.post("/auth/device/", {**credentials, "device_credential": "equivocada"})
    assert owner.get(f"/devices/{device['id']}/").data["last_seen_at"] is None

    attached = owner.post("/auth/device/", credentials)

    assert attached.status_code == 200
    owner.use(attached.data)
    assert owner.get(f"/devices/{device['id']}/").data["last_seen_at"] is not None


def test_a_cashier_enters_with_a_pin_and_gets_locked_after_five_failures(owner: Actor) -> None:
    device = _enroll(owner)
    cashier = testing.invite(owner, "cajera@example.com", ROLE_CASHIER)
    pin_body = {"user_id": str(cashier.user_id), "device_id": device["id"]}
    login_body = {**pin_body, "device_credential": device["credential"]}

    assert owner.post("/pins/", {**pin_body, "pin": "12"}).status_code == 422
    assert owner.post("/pins/", {**pin_body, "pin": "4821"}).status_code == 204
    assert cashier.post("/pins/", {**pin_body, "pin": "0000"}).status_code == 403

    entered = owner.post("/auth/pin/", {**login_body, "pin": "4821"})
    assert entered.status_code == 200, entered.data
    assert entered.data["summary"]["user"]["id"] == str(cashier.user_id)
    assert entered.data["summary"]["device"]["id"] == device["id"]

    for _ in range(5):
        assert owner.post("/auth/pin/", {**login_body, "pin": "9999"}).status_code == 401
    locked = owner.post("/auth/pin/", {**login_body, "pin": "4821"})
    assert locked.status_code == 401

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT hash_pin, bloqueado_hasta FROM sis.sis_pin_usuario WHERE id_usuario_fk = %s",
            [cashier.user_id],
        )
        pin_hash, locked_until = cursor.fetchone()
    assert pin_hash.startswith("$argon2id$")
    assert locked_until is not None


def test_pin_login_needs_the_device_credential(owner: Actor) -> None:
    device = _enroll(owner)
    owner.post("/pins/", {"user_id": str(owner.user_id), "device_id": device["id"], "pin": "4821"})

    response = owner.post(
        "/auth/pin/",
        {
            "user_id": str(owner.user_id),
            "device_id": device["id"],
            "device_credential": "equivocada",
            "pin": "4821",
        },
    )
    unknown = owner.post(
        "/auth/pin/",
        {
            "user_id": str(owner.user_id),
            "device_id": str(uuid.uuid7()),
            "device_credential": device["credential"],
            "pin": "4821",
        },
    )

    assert response.status_code == unknown.status_code == 401
