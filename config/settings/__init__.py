"""Elige la configuración según COMPANION_ENV."""

from config.env import current_environment

ENVIRONMENT = current_environment()

if ENVIRONMENT == "dev":
    from config.settings.dev import *  # noqa: F403
else:
    from config.settings.test import *  # noqa: F403
