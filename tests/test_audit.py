"""Auditoría y bitácora: las llena la base con disparadores, no el código."""

import json
from typing import Any

import pytest
from django.db import ProgrammingError, connection, transaction

from common.constants import (
    AUDIT_MOMENT_AFTER,
    AUDIT_MOMENT_BEFORE,
    AUDIT_OPERATION_CREATE,
    AUDIT_OPERATION_DEACTIVATE,
    AUDIT_OPERATION_LOGIN,
    AUDIT_OPERATION_REACTIVATE,
    AUDIT_OPERATION_UPDATE,
    ORIGIN_API,
    ORIGIN_IDS,
    SYSTEM_USER_ID,
)
from common.testing import Actor, acting_as

pytestmark = pytest.mark.django_db

NEW_BRANCH = {"name": "Sucursal Norte", "code": "NTE", "time_zone_id": 1}


def _rows(sql: str, params: list[Any]) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column.name for column in cursor.description]
        rows = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
    for row in rows:
        if isinstance(row.get("valores"), str):
            row["valores"] = json.loads(row["valores"])
    return rows


def _log(table: str, record_id: Any) -> list[dict[str, Any]]:
    return _rows(
        "SELECT * FROM aud.aud_bitacora WHERE tabla = %s AND id_registro = %s "
        "ORDER BY id_bitacora_pk",
        [table, str(record_id)],
    )


def test_audit_fields_are_filled_by_the_database(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    row = _rows("SELECT * FROM sis.sis_sucursal WHERE id_sucursal_pk = %s", [branch["id"]])[0]

    assert row["version"] == 1
    assert row["creado_por"] == row["actualizado_por"] == owner.user_id
    assert row["creado_en"] == row["actualizado_en"]
    assert row["id_negocio_fk"] == owner.tenant_id


def test_the_client_cannot_forge_audit_fields(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    with acting_as(owner.tenant_id, owner.user_id), connection.cursor() as cursor:
        cursor.execute(
            "UPDATE sis.sis_sucursal SET version = 99, creado_por = %s, creado_en = '2000-01-01', "
            "nombre = 'Otra' WHERE id_sucursal_pk = %s",
            [SYSTEM_USER_ID, branch["id"]],
        )
        row = _rows("SELECT * FROM sis.sis_sucursal WHERE id_sucursal_pk = %s", [branch["id"]])[0]

    assert row["version"] == 2
    assert row["creado_por"] == owner.user_id
    assert row["creado_en"].year != 2000
    assert row["actualizado_por"] == owner.user_id


def test_the_log_keeps_the_before_and_the_after_of_each_change(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data
    owner.patch(f"/branches/{branch['id']}/", {"name": "Norte 2"})
    owner.delete(f"/branches/{branch['id']}/")
    owner.post(f"/branches/{branch['id']}/reactivate/")

    log = _log("sis_sucursal", branch["id"])

    assert [
        (entry["id_operacion_bitacora_fk"], entry["id_momento_bitacora_fk"]) for entry in log
    ] == [
        (AUDIT_OPERATION_CREATE, AUDIT_MOMENT_AFTER),
        (AUDIT_OPERATION_UPDATE, AUDIT_MOMENT_BEFORE),
        (AUDIT_OPERATION_UPDATE, AUDIT_MOMENT_AFTER),
        (AUDIT_OPERATION_DEACTIVATE, AUDIT_MOMENT_BEFORE),
        (AUDIT_OPERATION_DEACTIVATE, AUDIT_MOMENT_AFTER),
        (AUDIT_OPERATION_REACTIVATE, AUDIT_MOMENT_BEFORE),
        (AUDIT_OPERATION_REACTIVATE, AUDIT_MOMENT_AFTER),
    ]
    before, after = log[1], log[2]
    assert before["id_operacion"] == after["id_operacion"] != log[0]["id_operacion"]
    assert before["valores"]["nombre"] == "Sucursal Norte"
    assert after["valores"]["nombre"] == "Norte 2"
    assert after["valores"]["version"] == 2


def test_the_log_records_who_from_where_and_in_which_request(owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    entry = _log("sis_sucursal", branch["id"])[0]

    assert entry["creado_por"] == owner.user_id
    assert entry["id_negocio_fk"] == owner.tenant_id
    assert entry["esquema"] == "sis"
    assert str(entry["direccion_ip"]) == "127.0.0.1"
    assert entry["id_peticion"] is not None
    assert entry["id_origen_operacion_fk"] == ORIGIN_IDS[ORIGIN_API]
    assert entry["usuario_bd"] == "companion_escritura"


def test_the_log_never_stores_secrets(owner: Actor) -> None:
    sessions = _rows(
        "SELECT valores FROM aud.aud_bitacora WHERE tabla = 'sis_sesion' "
        "AND id_operacion_bitacora_fk = %s",
        [AUDIT_OPERATION_CREATE],
    )

    assert sessions
    assert not [key for entry in sessions for key in entry["valores"] if key.startswith("hash_")]
    assert owner.refresh_token not in str(sessions)


def test_logins_are_logged(owner: Actor) -> None:
    logins = _rows(
        "SELECT * FROM aud.aud_bitacora WHERE id_operacion_bitacora_fk = %s",
        [AUDIT_OPERATION_LOGIN],
    )

    assert [entry["id_registro"] for entry in logins] == [str(owner.summary["session_id"])]
    assert logins[0]["creado_por"] == owner.user_id


def test_the_log_of_one_business_is_invisible_to_another(owner: Actor, other_owner: Actor) -> None:
    branch = owner.post("/branches/", NEW_BRANCH).data

    with acting_as(other_owner.tenant_id):
        assert _log("sis_sucursal", branch["id"]) == []
    with acting_as(owner.tenant_id):
        assert len(_log("sis_sucursal", branch["id"])) == 1


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE aud.aud_bitacora SET tabla = 'otra'",
        "DELETE FROM aud.aud_bitacora",
        "INSERT INTO aud.aud_bitacora SELECT * FROM aud.aud_bitacora",
    ],
)
def test_the_api_connection_cannot_alter_the_log(owner: Actor, statement: str) -> None:
    with (
        acting_as(owner.tenant_id),
        pytest.raises(ProgrammingError, match="permission denied"),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(statement)
