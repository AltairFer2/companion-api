"""Consulta de la bitácora: el antes y el después de cada cambio, juntos."""

import pytest

from common import testing
from common.constants import AUDIT_OPERATION_CREATE, AUDIT_OPERATION_UPDATE
from common.permissions import ROLE_ADMIN, ROLE_MANAGER
from common.testing import Actor

pytestmark = pytest.mark.django_db

NEW_BRANCH = {"name": "Sucursal Norte", "code": "NTE", "time_zone_id": 1}


def test_a_change_comes_with_its_before_and_after(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data
    owner.patch(f"/branches/{branch['id']}/", {"name": "Norte 2"})

    log = owner.get("/audit-log/", table="sis_sucursal", record_id=branch["id"])

    assert log.status_code == 200, log.data
    assert log.data["count"] == 2
    change, creation = log.data["results"]
    assert change["operation_type_id"] == AUDIT_OPERATION_UPDATE
    assert change["before"]["nombre"] == "Sucursal Norte"
    assert change["after"]["nombre"] == "Norte 2"
    assert change["user_id"] == str(owner.user_id)
    assert change["user_name"] == owner.summary["user"]["name"]
    assert change["ip_address"] == "127.0.0.1"
    assert creation["operation_type_id"] == AUDIT_OPERATION_CREATE
    assert creation["before"] is None
    assert creation["after"]["clave"] == "NTE"


def test_the_log_is_paginated_and_filtered(owner: Actor) -> None:
    owner.post("/branches/", NEW_BRANCH)

    first = owner.get("/audit-log/", page_size=2)
    creations = owner.get("/audit-log/", operation_type_id=AUDIT_OPERATION_CREATE, page_size=100)
    nothing = owner.get("/audit-log/", until="2000-01-01T00:00:00-06:00")

    assert len(first.data["results"]) == 2
    assert first.data["count"] > 2
    assert {entry["operation_type_id"] for entry in creations.data["results"]} == {
        AUDIT_OPERATION_CREATE
    }
    assert nothing.data == {"count": 0, "results": []}


@pytest.mark.parametrize(
    "params", [{"table": "sis_sucursal; DROP"}, {"page_size": 1000}, {"user_id": "no-es-uuid"}]
)
def test_invalid_filters_are_rejected(owner: Actor, params: dict[str, object]) -> None:
    response = owner.get("/audit-log/", **params)

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_the_log_never_shows_encrypted_values_or_secrets(owner: Actor) -> None:
    roles = owner.get("/roles/").data["results"]
    owner.post("/invitations/", {"email": "nueva@example.com", "role": roles[0]["id"]})

    invitations = owner.get("/audit-log/", table="sis_invitacion").data["results"]
    sessions = owner.get("/audit-log/", table="sis_sesion").data["results"]

    assert invitations
    assert sessions
    assert "nueva@example.com" not in str(invitations)
    keys = {key for entry in (*invitations, *sessions) for key in (entry["after"] or {})}
    assert not [
        key for key in keys if key.endswith(("_cifrado", "_huella")) or key.startswith("hash_")
    ]


def test_only_owner_and_admin_can_read_the_log(owner: Actor) -> None:
    admin = testing.invite(owner, "admin@example.com", ROLE_ADMIN)
    manager = testing.invite(owner, "gerente@example.com", ROLE_MANAGER)

    assert admin.get("/audit-log/").status_code == 200
    assert manager.get("/audit-log/").status_code == 403


def test_one_business_never_reads_the_log_of_another(owner: Actor, other_owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    theirs = other_owner.get("/audit-log/", record_id=branch["id"])

    assert theirs.data == {"count": 0, "results": []}
