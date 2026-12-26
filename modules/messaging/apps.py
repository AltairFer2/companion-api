"""Registro del módulo `messaging`."""

from django.apps import AppConfig


class MessagingConfig(AppConfig):
    name = "modules.messaging"
    label = "messaging"
    verbose_name = "Tickets por WhatsApp"

    def ready(self) -> None:
        # Suscribe el módulo a la venta completada.
        from modules.messaging import handlers  # noqa: F401
        from modules.messaging.gateways import configured_gateway

        # Un gateway mal escrito debe verse al arrancar, no en el primer ticket.
        configured_gateway()
