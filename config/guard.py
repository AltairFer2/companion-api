"""Guarda contra mezclas de entornos.

La API se niega a arrancar si el nombre de la base no corresponde al entorno
activo. Así un `.env` mal copiado nunca apunta `dev` a la base de `test`, ni
al revés.
"""

from django.core.exceptions import ImproperlyConfigured


def ensure_database_matches_environment(environment: str, database_name: str) -> None:
    """Exige que la base termine en `_<entorno>`: `companion_pos_dev` en `dev`."""
    expected_suffix = f"_{environment}"
    if not database_name.endswith(expected_suffix):
        raise ImproperlyConfigured(
            f"La base '{database_name}' no corresponde al entorno '{environment}': "
            f"su nombre debe terminar en '{expected_suffix}'."
        )
