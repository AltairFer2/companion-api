"""A qué eventos de otros módulos reacciona `messaging`."""

from common.events import SALE_COMPLETED, subscribe
from common.models import PendingEvent
from modules.messaging import services


@subscribe(SALE_COMPLETED)
def queue_sale_ticket(event: PendingEvent) -> None:
    services.queue_automatic_delivery(event.source_id)
