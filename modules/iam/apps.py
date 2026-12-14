"""Registro del módulo `iam`."""

from django.apps import AppConfig


class IamConfig(AppConfig):
    name = "modules.iam"
    label = "iam"
    verbose_name = "Usuarios, roles y dispositivos"

    def ready(self) -> None:
        # Registra cómo se describe la autenticación en el contrato OpenAPI.
        from modules.iam import schema  # noqa: F401
