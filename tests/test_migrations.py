"""Las migraciones en SQL se aplican en orden y cada una tiene su reversa."""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from django.conf import settings
from psycopg import sql

from common import database

SCHEMAS = ["sis", "cat", "ope", "aud"]


@pytest.fixture
def scratch_database() -> Iterator[str]:
    """Base desechable, aparte de la que usan las demás pruebas."""
    name = f"pytest_{uuid.uuid4().hex[:10]}_reversa_{settings.DATABASE_NAME}"
    with database.supervisor_connection(
        database.MAINTENANCE_DATABASE, autocommit=True
    ) as connection:
        database.ensure_roles(connection)
        database.create_database(connection, name)
    try:
        yield name
    finally:
        with database.supervisor_connection(
            database.MAINTENANCE_DATABASE, autocommit=True
        ) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {name} WITH (FORCE)").format(
                    name=sql.Identifier(name)
                )
            )


def _objects_left(connection: psycopg.Connection) -> list[str]:
    tables = connection.execute(
        "SELECT table_schema || '.' || table_name FROM information_schema.tables "
        "WHERE table_schema = ANY(%s)",
        (SCHEMAS,),
    ).fetchall()
    routines = connection.execute(
        "SELECT routine_schema || '.' || routine_name FROM information_schema.routines "
        "WHERE routine_schema = ANY(%s)",
        (SCHEMAS,),
    ).fetchall()
    return sorted(row[0] for row in (*tables, *routines))


def test_every_migration_has_its_reverse_file() -> None:
    migrations = database.discover_migrations(settings.MIGRATIONS_DIR)

    assert [migration.number for migration in migrations] == list(range(1, len(migrations) + 1))
    assert [m.path.name for m in migrations if not m.reverse_path.exists()] == []


def test_migrations_apply_and_revert_cleanly(scratch_database: str) -> None:
    total = len(database.discover_migrations(settings.MIGRATIONS_DIR))

    with database.supervisor_connection(scratch_database) as connection:
        applied = database.apply_pending(connection, settings.MIGRATIONS_DIR)
        assert len(applied) == total
        # Volver a aplicar no hace nada.
        assert database.apply_pending(connection, settings.MIGRATIONS_DIR) == []

        reverted = []
        while (migration := database.revert_last(connection, settings.MIGRATIONS_DIR)) is not None:
            reverted.append(migration.number)
        assert reverted == list(range(total, 0, -1))
        assert _objects_left(connection) == []
        connection.commit()

        # Y se pueden volver a aplicar desde cero.
        assert len(database.apply_pending(connection, settings.MIGRATIONS_DIR)) == total
