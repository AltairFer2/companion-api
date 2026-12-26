"""API pública del módulo `messaging`: la plantilla del ticket y sus envíos.

Completar una venta deja su envío pendiente. Mandarlo es otra tarea, en tres
pasos: apartar el envío, mandarlo sin ninguna transacción abierta y anotar el
resultado. Así un gateway lento no detiene a nadie ni bloquea registros.
"""

import logging
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from common import background, catalogs, tenancy
from common.constants import ORIGIN_SYSTEM
from common.errors import DomainError
from common.locks import lock_for_transaction
from common.services import BaseService
from modules.customers import services as customers
from modules.iam import services as iam
from modules.messaging import rendering
from modules.messaging.gateways import OutgoingTicket, SendResult, configured_gateway
from modules.messaging.models import (
    DELIVERY_FAILED,
    DELIVERY_OMITTED,
    DELIVERY_PENDING,
    DELIVERY_SENT,
    ERROR_MAX_LENGTH,
    OMITTED_CANCELLED_SALE,
    OMITTED_DAILY_LIMIT,
    OMITTED_LATE_SALE,
    OMITTED_NO_CONSENT,
    OMITTED_NO_PHONE,
    TicketDelivery,
    TicketDeliveryContent,
    TicketTemplate,
)
from modules.org import services as org
from modules.sales import services as sales

logger = logging.getLogger(__name__)

DAILY_LIMIT_PROPERTY = "limite_diario_tickets_whatsapp"
# Un ticket automático que llega mucho después de la compra solo confunde.
AUTOMATIC_WINDOW = timedelta(hours=24)
MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 60
# Lo que un envío queda apartado mientras sale. Si el proceso se cae a la mitad,
# al vencer lo retoma el barrido.
SENDING_LEASE = timedelta(minutes=10)
SWEEP_BATCH = 500

TEMPLATE_TEXTS = ("header", "body", "footer")


class DeliveryNotPossibleError(DomainError):
    default_code = "envio_no_posible"
    default_detail = "No se puede enviar el ticket de esta venta."


class DeliveryInProgressError(DomainError):
    status_code = 409
    default_code = "envio_en_curso"
    default_detail = "El ticket de esta venta ya se está enviando."


# --- Plantilla --------------------------------------------------------------------


def default_template() -> TicketTemplate:
    """La plantilla predeterminada del negocio de la transacción. Si no existe, la crea."""
    template: TicketTemplate | None = TicketTemplate.objects.filter(is_default=True).first()
    if template is not None:
        return template
    with transaction.atomic():
        lock_for_transaction(f"plantilla_ticket:{tenancy.current_tenant_id()}")
        template, _ = TicketTemplate.objects.get_or_create(
            is_default=True,
            defaults={
                "name": rendering.DEFAULT_NAME,
                "header": rendering.DEFAULT_HEADER,
                "body": rendering.DEFAULT_BODY,
                "footer": rendering.DEFAULT_FOOTER,
            },
        )
    return template


class TicketTemplateService(BaseService[TicketTemplate]):
    model = TicketTemplate

    @transaction.atomic
    def update(
        self,
        instance: TicketTemplate,
        changes: Mapping[str, Any],
        *,
        expected_version: int | None = None,
    ) -> TicketTemplate:
        """Cambiar el texto sube `template_version`: cada envío guarda con cuál salió."""
        locked = self.lock(instance, expected_version=expected_version)
        fields = dict(changes)
        if any(name in fields and fields[name] != getattr(locked, name) for name in TEMPLATE_TEXTS):
            fields["template_version"] = locked.template_version + 1
        return super().update(locked, fields)


def preview(draft: Mapping[str, Any]) -> str:
    """El ticket de una venta de ejemplo, con los cambios sin guardar de `draft`."""
    template = default_template()
    for name in TEMPLATE_TEXTS:
        if name in draft:
            # Solo en memoria: la vista previa nunca guarda.
            setattr(template, name, draft[name])
    sample = sales.SaleTicket(
        sale_id=uuid.uuid7(),
        branch_id=uuid.uuid7(),
        customer_id=None,
        folio="A-000123",
        occurred_at=timezone.now(),
        total=Decimal("146.50"),
        is_cancelled=False,
        lines=(
            sales.TicketLine("Cuaderno profesional", Decimal(2), Decimal("90.00")),
            sales.TicketLine("Pluma azul", Decimal(5), Decimal("56.50")),
        ),
    )
    values = rendering.ticket_values(
        sample, business=_business_name(), branch="Matriz", customer="Ana López"
    )
    return rendering.render(template, values)


def _business_name() -> str:
    return org.get_business(tenancy.current_tenant_id()).name


# --- Dejar un envío pendiente ------------------------------------------------------


def _enqueue_on_commit(delivery: TicketDelivery) -> None:
    from modules.messaging.tasks import send_ticket

    transaction.on_commit(
        partial(background.enqueue, send_ticket, str(delivery.tenant_id), str(delivery.id))
    )


@transaction.atomic
def queue_automatic_delivery(sale_id: uuid.UUID) -> TicketDelivery | None:
    """Deja pendiente el ticket de una venta recién cobrada. Uno solo por venta.

    Una venta sin cliente no tiene a quién mandarlo: no deja envío.
    """
    sale = sales.sale_ticket(sale_id)
    if sale.customer_id is None:
        return None
    delivery: TicketDelivery
    delivery, created = TicketDelivery.all_objects.get_or_create(
        idempotency_key=f"venta:{sale_id}",
        defaults={"sale_id": sale_id, "branch_id": sale.branch_id},
    )
    if created:
        _enqueue_on_commit(delivery)
    return delivery


class TicketDeliveryService(BaseService[TicketDelivery]):
    model = TicketDelivery

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> TicketDelivery:
        """Reenvío que pide una persona: un envío aparte, que cuenta para el límite.

        A quien lo pide se le dice de inmediato por qué no se puede, en lugar de
        dejar un envío omitido. No le aplica la ventana de 24 horas.
        """
        sale = sales.sale_ticket(data["sale_id"])
        user_id = tenancy.current().user_id
        if user_id is None or not iam.user_can_access_branch(user_id, sale.branch_id):
            raise sales.BranchNotAllowedError("No tienes acceso a la sucursal de esta venta.")
        _lock_deliveries()
        if TicketDelivery.objects.filter(sale_id=sale.sale_id, state_id=DELIVERY_PENDING).exists():
            raise DeliveryInProgressError()
        reason_id = _omission_reason(sale, is_manual=True)
        if reason_id is not None:
            reason = catalogs.by_id(catalogs.DELIVERY_OMISSION_REASONS)[reason_id]
            raise DeliveryNotPossibleError(f"{reason['name']}.", data={"reason": reason["key"]})
        delivery_id = data.get("id") or uuid.uuid7()
        delivery = super().create(
            {
                "id": delivery_id,
                "sale_id": sale.sale_id,
                "branch_id": sale.branch_id,
                "is_manual": True,
                "idempotency_key": f"reenvio:{delivery_id}",
            }
        )
        _enqueue_on_commit(delivery)
        return delivery


# --- Reglas de envío -----------------------------------------------------------------


def _lock_deliveries() -> None:
    """Los envíos del negocio se apartan de uno en uno: dos a la vez no rebasan
    juntos el límite del día. El candado se suelta antes de mandar."""
    lock_for_transaction(f"envio_ticket:{tenancy.current_tenant_id()}")


def _daily_limit_reached(exclude: uuid.UUID | None) -> bool:
    """Cuenta lo que salió hoy y lo que está saliendo. El día es el de UTC-6."""
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    used = (
        TicketDelivery.all_objects.filter(
            state_id__in=(DELIVERY_PENDING, DELIVERY_SENT), last_attempt_at__gte=today
        )
        .exclude(pk=exclude)
        .count()
    )
    return used >= org.property_int(DAILY_LIMIT_PROPERTY)


def _omission_reason(
    sale: sales.SaleTicket, *, is_manual: bool, delivery_id: uuid.UUID | None = None
) -> int | None:
    """Por qué no debe salir el ticket, o nada si puede salir. Con lo vigente ahora."""
    if sale.is_cancelled:
        return OMITTED_CANCELLED_SALE
    contact = customers.whatsapp_contact(sale.customer_id) if sale.customer_id else None
    if contact is None or not contact.phone:
        return OMITTED_NO_PHONE
    if not contact.accepts:
        return OMITTED_NO_CONSENT
    if not is_manual and timezone.now() - sale.occurred_at > AUTOMATIC_WINDOW:
        return OMITTED_LATE_SALE
    if _daily_limit_reached(exclude=delivery_id):
        return OMITTED_DAILY_LIMIT
    return None


# --- Mandar ------------------------------------------------------------------------


@contextmanager
def _as_system(tenant_id: uuid.UUID) -> Iterator[None]:
    context = tenancy.SessionContext(tenant_id=tenant_id, origin=ORIGIN_SYSTEM)
    with transaction.atomic(), tenancy.session(context):
        yield


def _pending(delivery_id: uuid.UUID) -> TicketDelivery | None:
    delivery: TicketDelivery | None = (
        TicketDelivery.objects.select_for_update()
        .filter(pk=delivery_id, state_id=DELIVERY_PENDING)
        .first()
    )
    return delivery


def _prepare_content(delivery: TicketDelivery, sale: sales.SaleTicket) -> TicketDeliveryContent:
    """El texto se arma una vez y cada reintento manda el mismo, aunque la plantilla
    cambie. El teléfono sí es siempre el vigente: pudieron corregirlo."""
    if sale.customer_id is None:  # pragma: no cover - sin cliente ya se habría omitido
        raise RuntimeError("Una venta sin cliente no tiene a quién mandar su ticket.")
    contact = customers.whatsapp_contact(sale.customer_id)
    content = TicketDeliveryContent.objects.filter(delivery=delivery).first()
    if content is None:
        template = default_template()
        values = rendering.ticket_values(
            sale,
            business=_business_name(),
            branch=org.branch_names([sale.branch_id])[sale.branch_id],
            customer=contact.name,
        )
        content = TicketDeliveryContent(delivery=delivery, text=rendering.render(template, values))
        delivery.template = template
        delivery.template_version = template.template_version
    content.phone = contact.phone
    content.save()
    return content


def _claim(delivery_id: uuid.UUID) -> OutgoingTicket | None:
    """Aparta el envío y lo deja listo para salir. Nada si no toca o no debe salir."""
    delivery = _pending(delivery_id)
    now = timezone.now()
    if delivery is None or (delivery.next_attempt_at and delivery.next_attempt_at > now):
        return None
    _lock_deliveries()
    sale = sales.sale_ticket(delivery.sale_id)
    reason_id = _omission_reason(sale, is_manual=delivery.is_manual, delivery_id=delivery.id)
    if reason_id is not None:
        delivery.state_id = DELIVERY_OMITTED
        delivery.omission_reason_id = reason_id
        delivery.next_attempt_at = None
        delivery.save()
        return None
    content = _prepare_content(delivery, sale)
    delivery.attempts += 1
    delivery.last_attempt_at = now
    delivery.next_attempt_at = now + SENDING_LEASE
    delivery.save()
    return OutgoingTicket(
        tenant_id=delivery.tenant_id,
        delivery_id=delivery.id,
        idempotency_key=delivery.idempotency_key,
        phone=content.phone or "",
        text=content.text,
    )


def _record_sent(delivery_id: uuid.UUID, result: SendResult) -> None:
    delivery = _pending(delivery_id)
    if delivery is None:
        return
    delivery.state_id = DELIVERY_SENT
    delivery.sent_at = timezone.now()
    delivery.external_id = result.external_id
    delivery.is_simulated = result.is_simulated
    delivery.next_attempt_at = None
    delivery.last_error = None
    delivery.save()


def _record_failure(delivery_id: uuid.UUID, error: Exception, *, was_claimed: bool) -> int | None:
    """Anota el fallo. Devuelve en cuántos segundos reintentar, o nada si ya no toca."""
    # Solo la clase del error: su mensaje podría traer el teléfono o el texto.
    error_name = type(error).__name__[:ERROR_MAX_LENGTH]
    logger.error("Falló el envío %s: %s", delivery_id, error_name)
    delivery = _pending(delivery_id)
    if delivery is None:
        return None
    if not was_claimed:
        # Falló al prepararse y su intento se deshizo con la transacción: se cuenta
        # aquí, para que un envío que nunca puede salir no se reintente siempre.
        delivery.attempts += 1
    delivery.last_error = error_name
    wait = None
    if delivery.attempts >= MAX_ATTEMPTS:
        delivery.state_id = DELIVERY_FAILED
        delivery.next_attempt_at = None
    else:
        wait = RETRY_BASE_SECONDS * 2 ** (delivery.attempts - 1)
        delivery.next_attempt_at = timezone.now() + timedelta(seconds=wait)
    delivery.save()
    return wait


def send_delivery(tenant_id: uuid.UUID, delivery_id: uuid.UUID) -> int | None:
    """Manda un envío pendiente. Devuelve en cuántos segundos reintentar, si falló.

    Pedirlo dos veces no lo manda dos veces: solo una llamada logra apartarlo.
    """
    ticket = None
    try:
        with _as_system(tenant_id):
            ticket = _claim(delivery_id)
        if ticket is None:
            return None
        result = configured_gateway().send_ticket(ticket)
    except Exception as error:
        with _as_system(tenant_id):
            return _record_failure(delivery_id, error, was_claimed=ticket is not None)
    with _as_system(tenant_id):
        _record_sent(delivery_id, result)
    return None


def sweep_pending() -> int:
    """Vuelve a encolar los envíos pendientes que ya deberían haber salido."""
    from modules.messaging.tasks import send_ticket

    found = 0
    for tenant_id in tenancy.all_tenant_ids():
        with _as_system(tenant_id):
            due = list(
                TicketDelivery.objects.filter(
                    Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=timezone.now()),
                    state_id=DELIVERY_PENDING,
                )
                .order_by("pk")
                .values_list("id", flat=True)[:SWEEP_BATCH]
            )
        for delivery_id in due:
            background.enqueue(send_ticket, str(tenant_id), str(delivery_id))
        found += len(due)
    return found
