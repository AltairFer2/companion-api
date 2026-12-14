"""El aislamiento entre negocios lo impone la base, aunque al código se le olvide filtrar.

Las pruebas se conectan con el usuario de la API, así que aquí se ejercita la
seguridad por fila real, no una simulación.
"""

import uuid

import pytest
from django.db import ProgrammingError, connection, transaction

from common.testing import Actor, acting_as

pytestmark = pytest.mark.django_db

BRANCH_SQL = "SELECT nombre FROM sis.sis_sucursal ORDER BY nombre"
INSERT_BRANCH_SQL = """
    INSERT INTO sis.sis_sucursal
        (id_sucursal_pk, id_negocio_fk, nombre, clave, id_zona_horaria_fk, id_estatus_fk)
    VALUES (%s, %s, 'Infiltrada', 'INF', 1, 1)
"""


def _branch_names() -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(BRANCH_SQL)
        return [row[0] for row in cursor.fetchall()]


def test_a_query_without_filters_only_sees_the_current_business(
    owner: Actor, other_owner: Actor
) -> None:
    other_owner.post("/branches/", {"name": "Sucursal Norte", "code": "NTE", "time_zone_id": 1})

    with acting_as(owner.tenant_id):
        assert _branch_names() == ["Matriz"]
    with acting_as(other_owner.tenant_id):
        assert _branch_names() == ["Matriz", "Sucursal Norte"]


def test_without_a_business_nothing_is_visible(owner: Actor) -> None:
    with acting_as(None):
        assert _branch_names() == []


def test_an_update_cannot_reach_rows_of_another_business(owner: Actor, other_owner: Actor) -> None:
    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "UPDATE sis.sis_sucursal SET nombre = 'Robada' WHERE id_negocio_fk = %s",
            [other_owner.tenant_id],
        )
        assert cursor.rowcount == 0

    with acting_as(other_owner.tenant_id):
        assert _branch_names() == ["Matriz"]


def test_a_row_cannot_be_inserted_into_another_business(owner: Actor, other_owner: Actor) -> None:
    with (
        acting_as(owner.tenant_id),
        pytest.raises(ProgrammingError, match="row-level security"),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(INSERT_BRANCH_SQL, [uuid.uuid7(), other_owner.tenant_id])


def test_a_row_cannot_be_moved_to_another_business(owner: Actor, other_owner: Actor) -> None:
    with (
        acting_as(owner.tenant_id),
        pytest.raises(ProgrammingError, match="row-level security"),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute("UPDATE sis.sis_sucursal SET id_negocio_fk = %s", [other_owner.tenant_id])


@pytest.mark.parametrize(
    "statement",
    ["DELETE FROM sis.sis_sucursal", "TRUNCATE sis.sis_sucursal", "DROP TABLE sis.sis_sucursal"],
)
def test_the_api_connection_cannot_delete(owner: Actor, statement: str) -> None:
    with (
        acting_as(owner.tenant_id),
        pytest.raises(ProgrammingError),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(statement)

    with acting_as(owner.tenant_id):
        assert _branch_names() == ["Matriz"]


def test_the_api_connection_has_no_delete_privilege_on_any_table() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT esquema.nspname || '.' || tabla.relname
            FROM pg_class AS tabla
            JOIN pg_namespace AS esquema ON esquema.oid = tabla.relnamespace
            WHERE esquema.nspname IN ('sis', 'cat', 'ope', 'aud') AND tabla.relkind = 'r'
              AND (has_table_privilege(current_user, tabla.oid, 'DELETE')
                   OR has_table_privilege(current_user, tabla.oid, 'TRUNCATE'))
            """
        )
        assert cursor.fetchall() == []
        cursor.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert cursor.fetchone() == (False, False)


def test_every_table_of_a_business_enforces_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT tabla.relname
            FROM pg_class AS tabla
            JOIN pg_namespace AS esquema ON esquema.oid = tabla.relnamespace
            JOIN pg_attribute AS columna
              ON columna.attrelid = tabla.oid AND columna.attname = 'id_negocio_fk'
            WHERE esquema.nspname IN ('sis', 'cat', 'ope', 'aud') AND tabla.relkind = 'r'
              AND NOT (tabla.relrowsecurity AND tabla.relforcerowsecurity)
            """
        )
        assert cursor.fetchall() == []
