"""Eventos de dominio.

Un módulo avisa a los demás sin importarlos: escribe un evento en
`sis_evento_pendiente` dentro de la misma transacción que el cambio, y quien
quiera reaccionar se suscribe a ese tipo de evento.

El contenido de un evento nunca lleva un dato sensible: solo identificadores.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils import timezone

from common import tenancy
from common.constants import EVENT_FAILED, EVENT_PENDING, EVENT_PUBLISHED, ORIGIN_SYSTEM
from common.models import PendingEvent

logger = logging.getLogger(__name__)

# cat_tipo_evento: clave -> llave.
SALE_COMPLETED = "venta.completada"
CREDIT_GRANTED = "credito.otorgado"
CREDIT_PAYMENT_RECORDED = "credito.abono_registrado"
CREDIT_CANCELLED = "credito.cancelado"
EVENT_TYPE_IDS: dict[str, int] = {
    SALE_COMPLETED: 1,
    CREDIT_GRANTED: 2,
    CREDIT_PAYMENT_RECORDED: 3,
    CREDIT_CANCELLED: 4,
}
EVENT_TYPE_KEYS: dict[int, str] = {type_id: key for key, type_id in EVENT_TYPE_IDS.items()}

MAX_ATTEMPTS = 5

Handler = Callable[[PendingEvent], None]
_handlers: defaultdict[str, list[Handler]] = defaultdict(list)


def subscribe(event_type: str) -> Callable[[Handler], Handler]:
    """Registra una función que reacciona a un tipo de evento."""
    if event_type not in EVENT_TYPE_IDS:
        raise ValueError(f"Tipo de evento desconocido: {event_type}")

    def register(handler: Handler) -> Handler:
        if handler not in _handlers[event_type]:
            _handlers[event_type].append(handler)
        return handler

    return register


def handlers_for(event_type: str) -> list[Handler]:
    return list(_handlers[event_type])


def publish(event_type: str, source_id: uuid.UUID, payload: dict[str, Any]) -> PendingEvent:
    """Deja el evento pendiente en la transacción actual.

    Se entrega cuando la transacción se confirma; si esta se revierte, el
    evento desaparece con ella.
    """
    event: PendingEvent = PendingEvent.objects.create(
        event_type_id=EVENT_TYPE_IDS[event_type],
        source_id=source_id,
        payload=payload,
        occurred_at=timezone.now(),
    )
    tenant_id, event_id = str(event.tenant_id), str(event.id)
    transaction.on_commit(lambda: _enqueue(tenant_id, event_id))
    return event


def _enqueue(tenant_id: str, event_id: str) -> None:
    from common.tasks import deliver_event

    deliver_event.delay(tenant_id, event_id)


def deliver(tenant_id: uuid.UUID, event_id: uuid.UUID) -> bool:
    """Entrega un evento pendiente a sus suscriptores. Devuelve si quedó publicado.

    Entregar dos veces el mismo evento no repite nada: el segundo intento lo
    encuentra publicado. Cada suscriptor debe ser idempotente por su cuenta.
    """
    context = tenancy.SessionContext(tenant_id=tenant_id, origin=ORIGIN_SYSTEM)
    try:
        with transaction.atomic(), tenancy.session(context):
            event = PendingEvent.objects.select_for_update().filter(pk=event_id).first()
            if event is None:
                logger.warning("El evento %s no existe en ese negocio.", event_id)
                return False
            if event.state_id != EVENT_PENDING:
                return bool(event.state_id == EVENT_PUBLISHED)
            for handler in handlers_for(EVENT_TYPE_KEYS[event.event_type_id]):
                handler(event)
            event.state_id = EVENT_PUBLISHED
            event.published_at = timezone.now()
            event.attempts += 1
            event.save(update_fields=["state_id", "published_at", "attempts"])
            return True
    except Exception as error:
        # Solo se guarda la clase del error: su mensaje podría traer datos de personas.
        logger.exception("Falló la entrega del evento %s", event_id)
        _record_failure(context, event_id, type(error).__name__)
        return False


def _record_failure(context: tenancy.SessionContext, event_id: uuid.UUID, error_name: str) -> None:
    with transaction.atomic(), tenancy.session(context):
        event = PendingEvent.objects.select_for_update().get(pk=event_id)
        event.attempts += 1
        event.last_error = error_name
        if event.attempts >= MAX_ATTEMPTS:
            event.state_id = EVENT_FAILED
        event.save(update_fields=["attempts", "last_error", "state_id"])
