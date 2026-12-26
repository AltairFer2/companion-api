"""Tareas en segundo plano del módulo `messaging`."""

import uuid

from celery import shared_task

from common import background
from modules.messaging import services


@shared_task  # type: ignore[untyped-decorator]
def send_ticket(tenant_id: str, delivery_id: str) -> None:
    """Manda un ticket. Si falla, se vuelve a encolar con espera creciente."""
    wait = services.send_delivery(uuid.UUID(tenant_id), uuid.UUID(delivery_id))
    if wait is not None:
        background.enqueue(send_ticket, tenant_id, delivery_id, countdown=wait)


@shared_task  # type: ignore[untyped-decorator]
def sweep_pending_tickets() -> None:
    """Tarea periódica: retoma los tickets que se quedaron sin salir."""
    services.sweep_pending()
