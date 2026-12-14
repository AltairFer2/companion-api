"""Mantenimiento de la base con el usuario supervisor.

El supervisor no es una conexión del sistema: solo lo usan los comandos
`dbsetup` y `dbmigrate` y la base temporal de pytest. La API atiende todas sus
peticiones con la conexión de lectura y actualización.
"""

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import psycopg
from django.conf import settings
from psycopg import sql

from common.constants import STATUS_ACTIVE, STATUS_INACTIVE, SYSTEM_USER_ID
from config import env

MIGRATION_FILE_PATTERN = re.compile(r"^(?P<number>\d{4})_(?P<name>[a-z0-9_]+)\.sql$")
REVERSE_DIR_NAME = "reversa"
MAINTENANCE_DATABASE = "postgres"

WRITE_ROLE = "companion_escritura"
READ_ROLE = "companion_lectura"


class MigrationError(Exception):
    """Un archivo de migración no cumple las reglas de `migraciones/README.md`."""


@dataclass(frozen=True)
class Migration:
    number: int
    name: str
    path: Path

    @property
    def content(self) -> str:
        return self.path.read_text(encoding="utf-8")

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    @property
    def reverse_path(self) -> Path:
        return self.path.parent / REVERSE_DIR_NAME / self.path.name


@contextmanager
def supervisor_connection(
    database: str, *, autocommit: bool = False
) -> Iterator[psycopg.Connection]:
    """Abre una conexión con el usuario supervisor a la base indicada."""
    default = settings.DATABASES["default"]
    connection = psycopg.connect(
        host=str(default["HOST"]),
        port=str(default["PORT"]),
        dbname=database,
        user=env.read("COMPANION_BD_SUPERVISOR_USUARIO"),
        password=env.read("COMPANION_BD_SUPERVISOR_CONTRASENA"),
        autocommit=autocommit,
        options=f"-c timezone={settings.SERVER_TIME_ZONE}",
    )
    try:
        yield connection
    finally:
        connection.close()


def discover_migrations(directory: Path) -> list[Migration]:
    """Lee los archivos numerados de `migraciones/`, en orden y sin huecos."""
    migrations = []
    for path in sorted(directory.glob("*.sql")):
        match = MIGRATION_FILE_PATTERN.match(path.name)
        if match is None:
            raise MigrationError(
                f"'{path.name}' no sigue el formato 0001_descripcion.sql (minúsculas y guion bajo)."
            )
        migrations.append(Migration(int(match["number"]), match["name"], path))
    for position, migration in enumerate(migrations, start=1):
        if migration.number != position:
            raise MigrationError(
                f"La numeración de migraciones tiene un hueco o un repetido en "
                f"'{migration.path.name}': se esperaba el número {position:04d}."
            )
    return migrations


def ensure_roles(connection: psycopg.Connection) -> None:
    """Crea los dos usuarios con los que se conecta el sistema, si no existen.

    El de solo lectura lleva el atributo de replicación, que PowerSync exige.
    """
    roles = (
        (WRITE_ROLE, env.read("COMPANION_BD_ESCRITURA_CONTRASENA"), sql.SQL("")),
        (READ_ROLE, env.read("COMPANION_BD_LECTURA_CONTRASENA"), sql.SQL(" REPLICATION")),
    )
    for role, password, attributes in roles:
        exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        verb = sql.SQL("ALTER") if exists else sql.SQL("CREATE")
        connection.execute(
            sql.SQL("{verb} ROLE {role} LOGIN{attributes} PASSWORD {password}").format(
                verb=verb,
                role=sql.Identifier(role),
                attributes=attributes,
                password=sql.Literal(password),
            )
        )


def create_database(connection: psycopg.Connection, name: str) -> bool:
    """Crea la base con la hora fija del servidor. Devuelve si la creó."""
    exists = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
    if exists:
        return False
    connection.execute(
        sql.SQL("CREATE DATABASE {name} ENCODING 'UTF8' TEMPLATE template0").format(
            name=sql.Identifier(name)
        )
    )
    connection.execute(
        sql.SQL("ALTER DATABASE {name} SET timezone TO {zone}").format(
            name=sql.Identifier(name), zone=sql.Literal(settings.SERVER_TIME_ZONE)
        )
    )
    connection.execute(
        sql.SQL("REVOKE ALL ON DATABASE {name} FROM PUBLIC").format(name=sql.Identifier(name))
    )
    connection.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {name} TO {write}, {read}").format(
            name=sql.Identifier(name),
            write=sql.Identifier(WRITE_ROLE),
            read=sql.Identifier(READ_ROLE),
        )
    )
    return True


def applied_migrations(connection: psycopg.Connection) -> dict[int, str]:
    """Número y hash de cada migración aplicada y vigente."""
    table_exists = connection.execute("SELECT to_regclass('sis.sis_migracion')").fetchone()
    if table_exists is None or table_exists[0] is None:
        return {}
    rows = connection.execute(
        "SELECT numero, hash_contenido FROM sis.sis_migracion WHERE id_estatus_fk = %s",
        (STATUS_ACTIVE,),
    ).fetchall()
    return {int(number): str(content_hash) for number, content_hash in rows}


def _record_applied(connection: psycopg.Connection, migration: Migration) -> None:
    """Registra la migración. Si se había revertido, reactiva su registro."""
    connection.execute(
        """
        INSERT INTO sis.sis_migracion (
            id_migracion_pk, numero, nombre, hash_contenido, aplicada_en,
            id_estatus_fk, version, creado_por, creado_en, actualizado_por, actualizado_en
        )
        VALUES (uuidv7(), %(number)s, %(name)s, %(hash)s, now(),
                %(active)s, 1, %(user)s, now(), %(user)s, now())
        ON CONFLICT ON CONSTRAINT migracion_uq1 DO UPDATE
        SET nombre = EXCLUDED.nombre,
            hash_contenido = EXCLUDED.hash_contenido,
            aplicada_en = EXCLUDED.aplicada_en,
            id_estatus_fk = EXCLUDED.id_estatus_fk
        """,
        {
            "number": migration.number,
            "name": migration.name,
            "hash": migration.content_hash,
            "active": STATUS_ACTIVE,
            "user": SYSTEM_USER_ID,
        },
    )


def apply_pending(connection: psycopg.Connection, directory: Path) -> list[Migration]:
    """Aplica en orden las migraciones que falten. Cada una en su transacción."""
    migrations = discover_migrations(directory)
    applied = applied_migrations(connection)
    connection.commit()
    newly_applied = []
    for migration in migrations:
        recorded_hash = applied.get(migration.number)
        if recorded_hash is not None:
            if recorded_hash != migration.content_hash:
                raise MigrationError(
                    f"'{migration.path.name}' cambió después de aplicarse. Si todavía no tiene "
                    f"commit, reviértela y vuelve a aplicarla; si ya lo tiene, no se edita."
                )
            continue
        with connection.transaction():
            connection.execute(migration.content.encode("utf-8"))
            _record_applied(connection, migration)
        newly_applied.append(migration)
    return newly_applied


def revert_last(connection: psycopg.Connection, directory: Path) -> Migration | None:
    """Revierte la última migración aplicada con su archivo de `reversa/`."""
    migrations = {migration.number: migration for migration in discover_migrations(directory)}
    applied = applied_migrations(connection)
    connection.commit()
    if not applied:
        return None
    migration = migrations.get(max(applied))
    if migration is None:
        raise MigrationError(f"No existe el archivo de la migración {max(applied):04d}.")
    if not migration.reverse_path.exists():
        raise MigrationError(f"Falta la reversa de '{migration.path.name}' en {REVERSE_DIR_NAME}/.")
    with connection.transaction():
        connection.execute(migration.reverse_path.read_text(encoding="utf-8").encode("utf-8"))
        # La reversa de la primera migración elimina la propia tabla de registro.
        still_there = connection.execute("SELECT to_regclass('sis.sis_migracion')").fetchone()
        if still_there is not None and still_there[0] is not None:
            connection.execute(
                "UPDATE sis.sis_migracion SET id_estatus_fk = %s WHERE numero = %s",
                (STATUS_INACTIVE, migration.number),
            )
    return migration
