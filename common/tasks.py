"""Tareas en segundo plano de la capa común."""

import uuid

from celery import shared_task

from common import events

RETRY_BASE_SECONDS = 30


@shared_task(bind=True, max_retries=events.MAX_ATTEMPTS - 1)  # type: ignore[untyped-decorator]
def deliver_event(self, tenant_id: str, event_id: str) -> None:  # type: ignore[no-untyped-def]
    """Entrega un evento pendiente. Si falla, reintenta con espera creciente."""
    delivered = events.deliver(uuid.UUID(tenant_id), uuid.UUID(event_id))
    if not delivered and self.request.retries < self.max_retries:
        raise self.retry(countdown=RETRY_BASE_SECONDS * 2**self.request.retries)


@shared_task  # type: ignore[untyped-decorator]
def sweep_pending_events() -> None:
    """Tarea periódica: retoma los eventos que se quedaron sin entregar."""
    events.sweep_pending()


@shared_task  # type: ignore[untyped-decorator]
def rotate_keys_if_due() -> None:
    """Tarea diaria: rota la llave de cifrado cuando ya cumplió sus días."""
    from common import rotation

    rotation.rotate_if_due()
