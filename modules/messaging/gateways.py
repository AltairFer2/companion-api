"""Con qué se manda un ticket. Se elige con `COMPANION_WHATSAPP_GATEWAY`."""

import logging
import uuid
from dataclasses import dataclass, field
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OutgoingTicket:
    """Un ticket listo para salir. Al imprimirlo no aparecen el teléfono ni el texto.

    `idempotency_key` es la misma en cada reintento: si el proceso se cae entre
    mandar y anotarlo, el gateway puede reconocer que ese ticket ya salió.
    """

    tenant_id: uuid.UUID
    delivery_id: uuid.UUID
    idempotency_key: str
    phone: str = field(repr=False)
    text: str = field(repr=False)


@dataclass(frozen=True)
class SendResult:
    external_id: str | None = None
    is_simulated: bool = False


class WhatsAppGateway(Protocol):
    def send_ticket(self, ticket: OutgoingTicket) -> SendResult:
        """Manda el ticket o lanza un error si no pudo."""


class LoggingGateway:
    """No manda nada: anota los identificadores y deja el envío como simulado."""

    def send_ticket(self, ticket: OutgoingTicket) -> SendResult:
        logger.info(
            "Ticket simulado: envío %s del negocio %s", ticket.delivery_id, ticket.tenant_id
        )
        return SendResult(is_simulated=True)


GATEWAYS: dict[str, type[WhatsAppGateway]] = {"logging": LoggingGateway}


def configured_gateway() -> WhatsAppGateway:
    gateway = GATEWAYS.get(settings.WHATSAPP_GATEWAY)
    if gateway is None:
        raise ImproperlyConfigured(
            f"COMPANION_WHATSAPP_GATEWAY debe ser uno de: {', '.join(sorted(GATEWAYS))}."
        )
    return gateway()
