"""Sucursales: el recurso que prueba completo el viewset genérico."""

import uuid

import pytest

from common import testing
from common.permissions import ROLE_ADMIN, ROLE_CASHIER, ROLE_VIEWER
from common.testing import Actor

pytestmark = pytest.mark.django_db

NEW_BRANCH = {"name": "Sucursal Norte", "code": "NTE", "time_zone_id": 1}


def test_owner_creates_and_lists_branches(owner: Actor) -> None:
    created = owner.post("/branches/", NEW_BRANCH)

    assert created.status_code == 201, created.data
    assert created.data["version"] == 1
    assert created.data["is_active"] is True
    listed = owner.get("/branches/")
    assert listed.data["count"] == 2
    assert [branch["name"] for branch in listed.data["results"]] == ["Matriz", "Sucursal Norte"]


def test_the_device_can_generate_the_id_offline(owner: Actor) -> None:
    branch_id = str(uuid.uuid7())

    created = owner.post("/branches/", {**NEW_BRANCH, "id": branch_id})

    assert created.status_code == 201, created.data
    assert created.data["id"] == branch_id


def test_invalid_data_returns_the_single_error_shape(owner: Actor) -> None:
    response = owner.post("/branches/", {"name": "", "code": "X" * 50})

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"
    assert set(response.data["fields"]) == {"name", "code", "time_zone_id"}


def test_a_duplicate_code_is_a_conflict(owner: Actor) -> None:
    owner.post("/branches/", NEW_BRANCH)

    response = owner.post("/branches/", {**NEW_BRANCH, "name": "Otra"})

    assert response.status_code == 409
    assert response.data["code"] == "duplicado"
    assert "sis_sucursal" not in str(response.data)


def test_editing_checks_the_version(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    first = owner.patch(f"/branches/{branch['id']}/", {"name": "Norte 1", "version": 1})
    stale = owner.patch(f"/branches/{branch['id']}/", {"name": "Norte 2", "version": 1})

    assert first.status_code == 200
    assert first.data["version"] == 2
    assert stale.status_code == 409
    assert stale.data["code"] == "conflicto_version"
    assert owner.get(f"/branches/{branch['id']}/").data["name"] == "Norte 1"


def test_deleting_only_deactivates(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    assert owner.delete(f"/branches/{branch['id']}/").status_code == 204

    assert owner.get("/branches/").data["count"] == 1
    assert owner.get(f"/branches/{branch['id']}/").status_code == 404
    with_inactive = owner.get("/branches/", include_inactive="true")
    assert with_inactive.data["count"] == 2
    inactive = next(item for item in with_inactive.data["results"] if item["id"] == branch["id"])
    assert inactive["is_active"] is False

    reactivated = owner.post(f"/branches/{branch['id']}/reactivate/")
    assert reactivated.status_code == 200
    assert reactivated.data["is_active"] is True
    assert owner.get("/branches/").data["count"] == 2


def test_creating_with_an_idempotency_key_does_not_duplicate(owner: Actor) -> None:
    key = str(uuid.uuid4())

    first = owner.post("/branches/", NEW_BRANCH, **{"Idempotency-Key": key})
    second = owner.post("/branches/", NEW_BRANCH, **{"Idempotency-Key": key})
    reused = owner.post("/branches/", {**NEW_BRANCH, "code": "SUR"}, **{"Idempotency-Key": key})

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.data["id"] == first.data["id"]
    assert reused.status_code == 422
    assert reused.data["code"] == "llave_idempotencia_reutilizada"
    assert owner.get("/branches/").data["count"] == 2


def test_search_and_ordering(owner: Actor) -> None:
    owner.post("/branches/", NEW_BRANCH)
    owner.post("/branches/", {"name": "Sucursal Sur", "code": "SUR", "time_zone_id": 1})

    found = owner.get("/branches/", search="sucursal")
    ordered = owner.get("/branches/", ordering="-name")

    assert {branch["code"] for branch in found.data["results"]} == {"NTE", "SUR"}
    assert next(branch["name"] for branch in ordered.data["results"]) == "Sucursal Sur"


def test_one_business_never_sees_the_branches_of_another(owner: Actor, other_owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    assert other_owner.get("/branches/").data["count"] == 1
    assert other_owner.get(f"/branches/{branch['id']}/").status_code == 404
    assert other_owner.patch(f"/branches/{branch['id']}/", {"name": "Robada"}).status_code == 404
    assert other_owner.delete(f"/branches/{branch['id']}/").status_code == 404
    # El mismo código en otro negocio no choca.
    assert other_owner.post("/branches/", NEW_BRANCH).status_code == 201


def test_the_tenant_sent_by_the_client_is_ignored(owner: Actor, other_owner: Actor) -> None:
    created = owner.post("/branches/", {**NEW_BRANCH, "tenant_id": str(other_owner.tenant_id)})

    assert created.status_code == 201
    assert other_owner.get("/branches/").data["count"] == 1
    assert owner.get("/branches/").data["count"] == 2


@pytest.mark.parametrize(
    ("role", "can_view", "can_manage"),
    [(ROLE_ADMIN, True, True), (ROLE_VIEWER, True, False), (ROLE_CASHIER, False, False)],
)
def test_permissions_by_role(owner: Actor, role: str, can_view: bool, can_manage: bool) -> None:
    member = testing.invite(owner, f"{uuid.uuid4().hex[:6]}@example.com", role)

    listed = member.get("/branches/")
    created = member.post("/branches/", NEW_BRANCH)

    assert listed.status_code == (200 if can_view else 403)
    assert created.status_code == (201 if can_manage else 403)
    if not can_manage:
        assert created.data["code"] == "permission_denied"


def test_business_is_limited_to_the_one_in_the_token(owner: Actor, other_owner: Actor) -> None:
    listed = owner.get("/businesses/")

    assert [business["id"] for business in listed.data["results"]] == [str(owner.tenant_id)]
    assert owner.get(f"/businesses/{other_owner.tenant_id}/").status_code == 404
    renamed = owner.patch(f"/businesses/{owner.tenant_id}/", {"name": "La Central 2"})
    assert renamed.status_code == 200
    assert renamed.data["name"] == "La Central 2"


def test_properties_have_a_default_and_a_value_per_business(
    owner: Actor, other_owner: Actor
) -> None:
    listed = owner.get("/properties/")
    keys = {item["key"]: item for item in listed.data}

    assert "dias_rotacion_llave_cifrado" not in keys
    assert keys["permite_venta_sin_existencia"]["value"] == "si"
    assert keys["permite_venta_sin_existencia"]["is_default"] is True

    changed = owner.put("/properties/permite_venta_sin_existencia/", {"value": "no"})
    assert changed.status_code == 200
    assert changed.data["value"] == "no"
    assert changed.data["is_default"] is False
    theirs = {item["key"]: item for item in other_owner.get("/properties/").data}
    assert theirs["permite_venta_sin_existencia"]["value"] == "si"

    assert (
        owner.put("/properties/permite_venta_sin_existencia/", {"value": "tal vez"}).status_code
        == 422
    )
    assert owner.put("/properties/dias_rotacion_llave_cifrado/", {"value": "1"}).status_code == 422
    assert owner.put("/properties/no_existe/", {"value": "1"}).status_code == 404
