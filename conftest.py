"""Configuración de pytest.

Las pruebas corren contra una base temporal que pytest crea con las
migraciones en SQL y borra al terminar. Nunca tocan la base de `dev` ni la de
`test`. Se conectan con el usuario de la API (lectura y actualización), así
que el aislamiento entre negocios y el rechazo de un DELETE se prueban de
verdad, contra la base.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connections
from psycopg import sql
from rest_framework.test import APIClient

from common import database, testing

EMULATOR_HOST = "localhost:9099"


@pytest.fixture(scope="session")
def django_db_setup(django_db_blocker: object) -> Iterator[None]:
    """Crea la base temporal con las migraciones en SQL y la borra al final.

    Su nombre conserva el sufijo del entorno, así que la guarda contra mezclas
    sigue vigente durante las pruebas.
    """
    name = f"pytest_{uuid.uuid4().hex[:10]}_{settings.DATABASE_NAME}"
    with database.supervisor_connection(
        database.MAINTENANCE_DATABASE, autocommit=True
    ) as connection:
        database.ensure_roles(connection)
        database.create_database(connection, name)
    with database.supervisor_connection(name) as connection:
        database.apply_pending(connection, settings.MIGRATIONS_DIR)

    settings.DATABASES["default"]["NAME"] = name
    connections["default"].settings_dict["NAME"] = name
    connections["default"].close()
    try:
        yield
    finally:
        connections.close_all()
        with database.supervisor_connection(
            database.MAINTENANCE_DATABASE, autocommit=True
        ) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {name} WITH (FORCE)").format(
                    name=sql.Identifier(name)
                )
            )


@pytest.fixture(autouse=True)
def _test_settings(settings: object, tmp_path: Path) -> None:
    """Emulador de Firebase (tokens sin firma), sin límites de intentos, un solo
    origen permitido y las imágenes en una carpeta desechable."""
    settings.FIREBASE_AUTH_EMULATOR_HOST = EMULATOR_HOST  # type: ignore[attr-defined]
    settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["auth"] = None  # type: ignore[attr-defined]
    settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["files"] = None  # type: ignore[attr-defined]
    settings.CORS_ALLOWED_ORIGINS = [testing.APP_ORIGIN]  # type: ignore[attr-defined]
    settings.MEDIA_ROOT = tmp_path / "archivos"  # type: ignore[attr-defined]


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def owner(db: None) -> testing.Actor:
    """Propietario de un negocio recién registrado."""
    return testing.register_business("Papelería La Central")


@pytest.fixture
def other_owner(db: None) -> testing.Actor:
    """Propietario de otro negocio, para las pruebas de aislamiento."""
    return testing.register_business("Ferretería El Tornillo")
