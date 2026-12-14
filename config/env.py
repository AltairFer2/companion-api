"""Lectura de variables de entorno.

Toda la configuración sale de aquí. Si falta una variable obligatoria, el
proyecto no arranca y el mensaje dice cuál falta, sin mostrar valores.
"""

import os

from django.core.exceptions import ImproperlyConfigured

ENVIRONMENTS = ("dev", "test")


def read(name: str, default: str | None = None) -> str:
    """Devuelve la variable `name`. Sin valor ni predeterminado, no arranca."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if default is not None:
        return default
    raise ImproperlyConfigured(f"Falta la variable de entorno obligatoria {name}.")


def read_list(name: str, default: str = "") -> list[str]:
    """Devuelve una variable separada por comas como lista, sin vacíos."""
    return [item.strip() for item in read(name, default).split(",") if item.strip()]


def read_int(name: str, default: int) -> int:
    raw = read(name, str(default))
    try:
        return int(raw)
    except ValueError as error:
        raise ImproperlyConfigured(f"La variable de entorno {name} debe ser un entero.") from error


def current_environment() -> str:
    """Entorno activo según COMPANION_ENV: `dev` o `test`."""
    environment = read("COMPANION_ENV")
    if environment not in ENVIRONMENTS:
        valid = ", ".join(ENVIRONMENTS)
        raise ImproperlyConfigured(f"COMPANION_ENV debe ser uno de: {valid}.")
    return environment
