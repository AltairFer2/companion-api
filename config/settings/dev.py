"""Entorno `dev`: base local y, si se configura, el emulador de Firebase."""

from config import env
from config.settings.base import *  # noqa: F403

DEBUG = env.read("COMPANION_DEPURACION", "no") == "si"
