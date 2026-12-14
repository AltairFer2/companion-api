"""Entorno `test`: base en la nube y el proyecto real de Firebase.

No se levanta hasta que exista esa base. Aquí solo se endurece lo que en `dev`
se relaja.
"""

from django.core.exceptions import ImproperlyConfigured

from config.settings.base import *  # noqa: F403
from config.settings.base import FIREBASE_AUTH_EMULATOR_HOST

if FIREBASE_AUTH_EMULATOR_HOST:
    raise ImproperlyConfigured(
        "El emulador de Firebase solo se permite en el entorno dev: "
        "quita COMPANION_FIREBASE_EMULADOR."
    )

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
