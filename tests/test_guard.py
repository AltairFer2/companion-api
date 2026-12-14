"""La API se niega a arrancar si la base no corresponde al entorno activo."""

import os
import subprocess
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.guard import ensure_database_matches_environment


@pytest.mark.parametrize(
    ("environment", "database"),
    [
        ("dev", "companion_pos_dev"),
        ("test", "companion_pos_test"),
        ("dev", "pytest_ab12_companion_pos_dev"),
    ],
)
def test_accepts_the_database_of_its_environment(environment: str, database: str) -> None:
    ensure_database_matches_environment(environment, database)


@pytest.mark.parametrize(
    ("environment", "database"),
    [
        ("dev", "companion_pos_test"),
        ("test", "companion_pos_dev"),
        ("dev", "companion_pos"),
        ("dev", ""),
    ],
)
def test_rejects_the_database_of_another_environment(environment: str, database: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="no corresponde al entorno"):
        ensure_database_matches_environment(environment, database)


def _start_django(**overrides: str) -> subprocess.CompletedProcess[str]:
    """Arranca Django en otro proceso, con el entorno actual más los cambios dados."""
    return subprocess.run(
        [sys.executable, "-c", "import django; django.setup(); print('arrancó')"],
        env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings", **overrides},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_django_refuses_to_start_pointing_at_the_wrong_database() -> None:
    result = _start_django(COMPANION_ENV="dev", COMPANION_BD_NOMBRE="companion_pos_test")

    assert result.returncode != 0
    assert "no corresponde al entorno 'dev'" in result.stderr
    assert "arrancó" not in result.stdout


def test_django_starts_with_the_database_of_its_environment() -> None:
    result = _start_django(COMPANION_ENV="dev", COMPANION_BD_NOMBRE="companion_pos_dev")

    assert result.returncode == 0, result.stderr
    assert "arrancó" in result.stdout


def test_django_refuses_to_start_without_the_master_key() -> None:
    result = _start_django(COMPANION_LLAVE_MAESTRA="")

    assert result.returncode != 0
    assert "COMPANION_LLAVE_MAESTRA" in result.stderr


def test_test_environment_refuses_the_firebase_emulator() -> None:
    result = _start_django(
        COMPANION_ENV="test",
        COMPANION_BD_NOMBRE="companion_pos_test",
        COMPANION_FIREBASE_EMULADOR="localhost:9099",
    )

    assert result.returncode != 0
    assert "solo se permite en el entorno dev" in result.stderr
