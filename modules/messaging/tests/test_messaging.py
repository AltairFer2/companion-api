"""Tickets por WhatsApp: de la venta completada al envío, con sus reglas."""

import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from datetime import timedelta
from typing import Any

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.utils import timezone
from kombu.exceptions import OperationalError

from common import background, events, testing
from common.constants import EVENT_PUBLISHED
from common.models import PendingEvent
from common.permissions import (
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    ROLE_WAREHOUSE,
)
from common.tasks import deliver_event, sweep_pending_events
from common.testing import Actor, acting_as
from modules.messaging import gateways, rendering, services
from modules.messaging.gateways import OutgoingTicket, SendResult
from modules.messaging.models import (
    DELIVERY_FAILED,
    DELIVERY_OMITTED,
    DELIVERY_PENDING,
    DELIVERY_SENT,
    OMITTED_CANCELLED_SALE,
    OMITTED_DAILY_LIMIT,
    OMITTED_LATE_SALE,
    OMITTED_NO_CONSENT,
    OMITTED_NO_PHONE,
    TicketDelivery,
    TicketDeliveryContent,
    TicketTemplate,
)
from modules.messaging.tasks import send_ticket, sweep_pending_tickets

pytestmark = pytest.mark.django_db

PHONE = "5512345678"
STORED_PHONE = "+525512345678"
OnCommit = Callable[..., AbstractContextManager[Any]]


class FakeGateway:
    """Guarda lo que se le pide mandar. Falla mientras `failures` no llegue a cero."""

    def __init__(self) -> None:
        self.sent: list[OutgoingTicket] = []
        self.tried: list[OutgoingTicket] = []
        self.failures = 0
        self.before_sending: Callable[[], None] = lambda: None

    def send_ticket(self, ticket: OutgoingTicket) -> SendResult:
        self.tried.append(ticket)
        self.before_sending()
        if self.failures:
            self.failures -= 1
            raise ConnectionError(f"no se pudo mandar a {ticket.phone}: {ticket.text}")
        self.sent.append(ticket)
        return SendResult(external_id=f"externo-{len(self.sent)}")


@pytest.fixture
def gateway(monkeypatch: pytest.MonkeyPatch) -> FakeGateway:
    fake = FakeGateway()
    monkeypatch.setattr(services, "configured_gateway", lambda: fake)
    return fake


@pytest.fixture
def seller(owner: Actor) -> Actor:
    testing.attach_device(owner, owner)
    return owner


def _customer(actor: Actor, **overrides: Any) -> str:
    body = {"name": "Ana López", "phone": PHONE, "accepts_whatsapp": True, **overrides}
    response = actor.post("/customers/", body)
    assert response.status_code == 201, response.data
    return str(response.data["id"])


def _sell(actor: Actor, customer_id: str | None, **overrides: Any) -> str:
    """Una venta registrada, con sus tareas todavía sin correr."""
    variant = testing.create_variant(actor, f"SKU-{uuid.uuid4().hex[:6]}", "50.00", taxed=False)
    cash = actor.get("/payment-methods/").data["results"]
    method = next(row["id"] for row in cash if row["name"] == "Efectivo")
    response = actor.post(
        "/sales/",
        {
            "customer_id": customer_id,
            "lines": [{"variant_id": variant, "quantity": "2"}],
            "payments": [{"payment_method": method, "amount": "100.00"}],
            **overrides,
        },
    )
    assert response.status_code == 201, response.data
    return str(response.data["id"])


def _deliveries(actor: Actor, sale_id: str) -> list[TicketDelivery]:
    with acting_as(actor.tenant_id):
        return list(TicketDelivery.all_objects.filter(sale_id=sale_id).order_by("pk"))


def _only_delivery(actor: Actor, sale_id: str) -> TicketDelivery:
    (delivery,) = _deliveries(actor, sale_id)
    return delivery


def _content(actor: Actor, delivery: TicketDelivery) -> TicketDeliveryContent:
    with acting_as(actor.tenant_id):
        content: TicketDeliveryContent = TicketDeliveryContent.objects.get(delivery=delivery)
    return content


def _make_due(actor: Actor, delivery: TicketDelivery) -> None:
    """Como si ya hubiera pasado la espera del reintento."""
    with acting_as(actor.tenant_id):
        TicketDelivery.all_objects.filter(pk=delivery.pk).update(
            next_attempt_at=timezone.now() - timedelta(seconds=1)
        )


def _queue(actor: Actor, sale_id: str) -> TicketDelivery:
    """El envío que deja la venta, todavía sin mandarse."""
    with acting_as(actor.tenant_id):
        delivery = services.queue_automatic_delivery(uuid.UUID(sale_id))
    assert delivery is not None
    return delivery


# --- Criterio de cierre del Bloque A ---------------------------------------------------


def test_completing_a_sale_sends_its_ticket_once_even_if_the_event_repeats(
    seller: Actor, django_capture_on_commit_callbacks: OnCommit
) -> None:
    """Con `LoggingGateway`, sin dobles: de la venta por la API al envío enviado."""
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)

    (listed,) = seller.get("/ticket-deliveries/", sale_id=sale).data["results"]
    assert listed["state_id"] == DELIVERY_SENT
    assert listed["is_simulated"] is True
    assert listed["is_manual"] is False
    assert (listed["attempts"], listed["template_version"]) == (1, 1)
    assert listed["sent_at"] is not None

    with acting_as(seller.tenant_id):
        event = PendingEvent.objects.get(source_id=sale)
        assert event.state_id == EVENT_PUBLISHED
        # Como si el evento se hubiera vuelto a publicar completo.
        PendingEvent.objects.filter(pk=event.pk).update(state_id=1)
    with django_capture_on_commit_callbacks(execute=True):
        assert events.deliver(seller.tenant_id, event.id) is True

    delivery = _only_delivery(seller, sale)
    assert (delivery.state_id, delivery.attempts) == (DELIVERY_SENT, 1)


# --- Qué se manda y qué queda guardado ----------------------------------------------------


def test_the_ticket_carries_the_sale_and_goes_to_the_mexican_number(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)

    (ticket,) = gateway.sent
    assert ticket.phone == STORED_PHONE
    assert ticket.idempotency_key == f"venta:{sale}"
    for expected in ("Papelería La Central", "Matriz", "Ana López", "A-000001", "2 × ", "$100.00"):
        assert expected in ticket.text
    assert "{{" not in ticket.text
    delivery = _only_delivery(seller, sale)
    assert (delivery.external_id, delivery.is_simulated) == ("externo-1", False)
    content = _content(seller, delivery)
    assert (content.phone, content.text) == (STORED_PHONE, ticket.text)


def test_an_international_phone_is_respected(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller, phone="+1 415 555 2671")
    with django_capture_on_commit_callbacks(execute=True):
        _sell(seller, customer)

    assert [ticket.phone for ticket in gateway.sent] == ["+14155552671"]


def test_the_phone_is_never_stored_or_logged_in_clear(
    seller: Actor,
    django_capture_on_commit_callbacks: OnCommit,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)

    delivery = _only_delivery(seller, sale)
    simulated = [record for record in caplog.records if record.name == gateways.__name__]
    assert [record.getMessage() for record in simulated] == [
        f"Ticket simulado: envío {delivery.id} del negocio {seller.tenant_id}"
    ]
    ours = " ".join(
        record.getMessage()
        for record in caplog.records
        if record.name.startswith(("modules.", "common."))
    )
    with acting_as(seller.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT coalesce(string_agg(valores::text, ' '), '') FROM aud.aud_bitacora "
            "WHERE tabla LIKE 'ope_envio_ticket%'"
        )
        logged = cursor.fetchone()[0]
        cursor.execute("SELECT telefono_destino_cifrado FROM ope.ope_envio_ticket_contenido")
        sealed = bytes(cursor.fetchone()[0])
    assert PHONE not in ours
    assert "Ana López" not in ours
    assert PHONE not in logged
    assert PHONE.encode() not in sealed


def test_a_ticket_never_shows_its_phone_or_text_when_printed() -> None:
    ticket = OutgoingTicket(uuid.uuid7(), uuid.uuid7(), "venta:1", STORED_PHONE, "Hola, Ana")

    assert STORED_PHONE not in repr(ticket)
    assert "Ana" not in repr(ticket)


def test_the_api_never_returns_the_phone_or_the_text(
    seller: Actor, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        _sell(seller, customer)

    body = str(seller.get("/ticket-deliveries/").data)

    assert PHONE not in body
    assert "Ana López" not in body


# --- Cuándo no se manda ------------------------------------------------------------------


def test_a_sale_without_customer_leaves_no_delivery(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, None)

    assert _deliveries(seller, sale) == []
    assert gateway.tried == []


@pytest.mark.parametrize(
    ("customer", "reason"),
    [
        ({"phone": None}, OMITTED_NO_PHONE),
        ({"accepts_whatsapp": False}, OMITTED_NO_CONSENT),
    ],
)
def test_without_phone_or_consent_the_ticket_is_omitted(
    seller: Actor,
    gateway: FakeGateway,
    django_capture_on_commit_callbacks: OnCommit,
    customer: dict[str, Any],
    reason: int,
) -> None:
    buyer = _customer(seller, **customer)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, buyer)

    delivery = _only_delivery(seller, sale)
    assert (delivery.state_id, delivery.omission_reason_id) == (DELIVERY_OMITTED, reason)
    assert delivery.attempts == 0
    assert gateway.tried == []


def test_a_consent_withdrawn_before_a_retry_stops_the_ticket(
    seller: Actor, gateway: FakeGateway
) -> None:
    customer = _customer(seller)
    sale = _sell(seller, customer)
    delivery = _queue(seller, sale)
    gateway.failures = 1
    assert services.send_delivery(seller.tenant_id, delivery.id) == 60

    seller.patch(f"/customers/{customer}/", {"accepts_whatsapp": False})
    _make_due(seller, delivery)
    assert services.send_delivery(seller.tenant_id, delivery.id) is None

    assert _only_delivery(seller, sale).omission_reason_id == OMITTED_NO_CONSENT
    assert gateway.sent == []


@pytest.mark.parametrize(
    ("age", "state", "reason"),
    [
        (timedelta(hours=23, minutes=59), DELIVERY_SENT, None),
        (timedelta(hours=24, minutes=1), DELIVERY_OMITTED, OMITTED_LATE_SALE),
    ],
)
def test_a_sale_charged_more_than_a_day_ago_is_omitted(
    seller: Actor,
    gateway: FakeGateway,
    django_capture_on_commit_callbacks: OnCommit,
    age: timedelta,
    state: int,
    reason: int | None,
) -> None:
    """Es el caso de la venta cobrada sin conexión que sube después."""
    charged_at = (timezone.now() - age).isoformat()
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer, occurred_at=charged_at)

    delivery = _only_delivery(seller, sale)
    assert (delivery.state_id, delivery.omission_reason_id) == (state, reason)


def test_a_sale_cancelled_before_sending_is_omitted(seller: Actor, gateway: FakeGateway) -> None:
    sale = _sell(seller, _customer(seller))
    delivery = _queue(seller, sale)
    seller.post(f"/sales/{sale}/cancel/", {"reason": "Se arrepintió"})

    services.send_delivery(seller.tenant_id, delivery.id)

    assert _only_delivery(seller, sale).omission_reason_id == OMITTED_CANCELLED_SALE
    assert gateway.tried == []


def test_cancelling_after_sending_neither_changes_nor_sends_anything(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)

    with django_capture_on_commit_callbacks(execute=True):
        seller.post(f"/sales/{sale}/cancel/", {"reason": "Se arrepintió"})

    assert _only_delivery(seller, sale).state_id == DELIVERY_SENT
    assert len(gateway.sent) == 1


# --- Límite diario ------------------------------------------------------------------------


def _set_limit(owner: Actor, limit: int) -> None:
    response = owner.put(f"/properties/{services.DAILY_LIMIT_PROPERTY}/", {"value": str(limit)})
    assert response.status_code == 200, response.data


def test_the_daily_limit_omits_the_rest_and_manual_sends_count(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    _set_limit(seller, 2)
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        first = _sell(seller, customer)
    with django_capture_on_commit_callbacks(execute=True):
        assert seller.post("/ticket-deliveries/", {"sale_id": first}).status_code == 201
    with django_capture_on_commit_callbacks(execute=True):
        over = _sell(seller, customer)

    assert _only_delivery(seller, over).omission_reason_id == OMITTED_DAILY_LIMIT
    refused = seller.post("/ticket-deliveries/", {"sale_id": over})
    assert refused.status_code == 422
    assert refused.data["data"] == {"reason": "limite_diario"}
    assert len(gateway.sent) == 2

    # Con cupo otra vez, el omitido no sale solo: hay que reenviarlo.
    _set_limit(seller, 3)
    services.sweep_pending()
    assert len(gateway.sent) == 2
    with django_capture_on_commit_callbacks(execute=True):
        assert seller.post("/ticket-deliveries/", {"sale_id": over}).status_code == 201
    assert len(gateway.sent) == 3


def test_yesterdays_tickets_and_other_businesses_do_not_use_the_limit(
    seller: Actor,
    other_owner: Actor,
    gateway: FakeGateway,
    django_capture_on_commit_callbacks: OnCommit,
) -> None:
    testing.attach_device(other_owner, other_owner)
    _set_limit(seller, 1)
    theirs = _customer(other_owner)
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        _sell(other_owner, theirs)
        yesterday = _sell(seller, customer)
    with acting_as(seller.tenant_id):
        TicketDelivery.objects.filter(sale_id=yesterday).update(
            last_attempt_at=timezone.now() - timedelta(days=1)
        )

    with django_capture_on_commit_callbacks(execute=True):
        today = _sell(seller, customer)

    assert _only_delivery(seller, today).state_id == DELIVERY_SENT


def test_a_retry_does_not_use_the_limit_twice(seller: Actor, gateway: FakeGateway) -> None:
    _set_limit(seller, 1)
    sale = _sell(seller, _customer(seller))
    delivery = _queue(seller, sale)
    gateway.failures = 1
    services.send_delivery(seller.tenant_id, delivery.id)
    _make_due(seller, delivery)

    services.send_delivery(seller.tenant_id, delivery.id)

    assert _only_delivery(seller, sale).state_id == DELIVERY_SENT


# --- Reintentos --------------------------------------------------------------------------


def test_a_failing_gateway_is_retried_with_growing_waits_and_a_cap(
    seller: Actor, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    sale = _sell(seller, _customer(seller))
    delivery = _queue(seller, sale)
    gateway.failures = 99
    waits = []
    for _ in range(services.MAX_ATTEMPTS):
        waits.append(services.send_delivery(seller.tenant_id, delivery.id))
        _make_due(seller, delivery)

    assert waits == [60, 120, 240, 480, None]
    failed = _only_delivery(seller, sale)
    assert (failed.state_id, failed.attempts) == (DELIVERY_FAILED, services.MAX_ATTEMPTS)
    assert failed.last_error == "ConnectionError"
    assert services.send_delivery(seller.tenant_id, delivery.id) is None
    assert len(gateway.tried) == services.MAX_ATTEMPTS
    # El error del gateway traía el teléfono y el texto: no llegan al registro.
    assert PHONE not in caplog.text
    assert "Ana López" not in caplog.text


def test_a_retry_waits_its_turn(seller: Actor, gateway: FakeGateway) -> None:
    delivery = _queue(seller, _sell(seller, _customer(seller)))
    gateway.failures = 1
    services.send_delivery(seller.tenant_id, delivery.id)

    assert services.send_delivery(seller.tenant_id, delivery.id) is None

    assert len(gateway.tried) == 1


def test_a_ticket_being_sent_is_not_sent_again_by_another_process(
    seller: Actor, gateway: FakeGateway
) -> None:
    delivery = _queue(seller, _sell(seller, _customer(seller)))
    # Justo mientras el gateway manda, otra tarea pide el mismo envío.
    gateway.before_sending = lambda: (
        None if services.send_delivery(seller.tenant_id, delivery.id) is None else pytest.fail()
    )

    services.send_delivery(seller.tenant_id, delivery.id)

    assert len(gateway.tried) == 1


def test_a_process_that_died_while_sending_is_picked_up_by_the_sweep(
    seller: Actor, gateway: FakeGateway
) -> None:
    sale = _sell(seller, _customer(seller))
    delivery = _queue(seller, sale)
    with acting_as(seller.tenant_id):
        assert services._claim(delivery.id) is not None
    assert services.sweep_pending() == 0, "Todavía está apartado"

    _make_due(seller, delivery)
    sweep_pending_tickets()

    assert _only_delivery(seller, sale).state_id == DELIVERY_SENT
    assert [ticket.idempotency_key for ticket in gateway.sent] == [f"venta:{sale}"]


def test_a_ticket_that_cannot_be_prepared_also_reaches_the_cap(
    seller: Actor, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    sale = _sell(seller, _customer(seller))
    delivery = _queue(seller, sale)

    def explode(*args: Any, **kwargs: Any) -> str:
        raise KeyError("dato de Ana López")

    monkeypatch.setattr(rendering, "render", explode)
    for _ in range(services.MAX_ATTEMPTS):
        services.send_delivery(seller.tenant_id, delivery.id)
        _make_due(seller, delivery)

    failed = _only_delivery(seller, sale)
    assert (failed.state_id, failed.last_error) == (DELIVERY_FAILED, "KeyError")
    assert gateway.tried == []


def test_editing_the_template_between_retries_neither_duplicates_nor_changes_the_ticket(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    sale = _sell(seller, customer)
    delivery = _queue(seller, sale)
    gateway.failures = 1
    services.send_delivery(seller.tenant_id, delivery.id)
    (template,) = seller.get("/ticket-templates/").data["results"]
    edited = seller.patch(f"/ticket-templates/{template['id']}/", {"body": "Otro texto"})
    assert edited.data["template_version"] == 2
    seller.patch(f"/customers/{customer}/", {"phone": "5587654321"})

    with django_capture_on_commit_callbacks(execute=True):
        _queue(seller, sale)
    _make_due(seller, delivery)
    services.send_delivery(seller.tenant_id, delivery.id)

    sent = _only_delivery(seller, sale)
    assert (sent.state_id, sent.template_version) == (DELIVERY_SENT, 1)
    first, second = gateway.tried
    assert first.text == second.text
    # El teléfono sí es el vigente: lo pudieron corregir por el error.
    assert second.phone == "+525587654321"


# --- Redis caído y barridos ----------------------------------------------------------------


@pytest.fixture
def broken_redis(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[], None]]:
    """Redis no responde hasta que se llame a la función que entrega."""

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise OperationalError("sin conexión")

    with monkeypatch.context() as patched:
        patched.setattr(deliver_event, "apply_async", refuse)
        patched.setattr(send_ticket, "apply_async", refuse)
        yield patched.undo


def test_a_sale_is_saved_with_redis_down_and_its_ticket_leaves_later(
    seller: Actor,
    gateway: FakeGateway,
    broken_redis: Callable[[], None],
    django_capture_on_commit_callbacks: OnCommit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)
    assert seller.get(f"/sales/{sale}/").status_code == 200
    assert _deliveries(seller, sale) == []

    # Vuelve Redis: el barrido entrega el evento y de ahí sale el ticket.
    broken_redis()
    monkeypatch.setattr(events, "SWEEP_AFTER", timedelta(minutes=-1))
    with django_capture_on_commit_callbacks(execute=True):
        sweep_pending_events()

    assert _only_delivery(seller, sale).state_id == DELIVERY_SENT
    assert len(gateway.sent) == 1


def test_enqueueing_reports_whether_it_worked(
    broken_redis: Callable[[], None],
) -> None:
    assert background.enqueue(send_ticket, "a", "b") is False


# --- Plantilla y vista previa ----------------------------------------------------------------


def test_every_business_is_born_with_one_editable_default_template(owner: Actor) -> None:
    (template,) = owner.get("/ticket-templates/").data["results"]
    assert template["is_default"] is True
    assert template["template_version"] == 1

    path = f"/ticket-templates/{template['id']}/"
    renamed = owner.patch(path, {"name": "Mi ticket", "version": template["version"]}).data
    assert renamed["template_version"] == 1, "Cambiar el nombre no cambia el texto"
    edited = owner.patch(path, {"body": "Gracias, {{ cliente }}", "footer": None}).data
    assert (edited["template_version"], edited["footer"]) == (2, None)
    stale = owner.patch(path, {"body": "Tarde", "version": template["version"]})
    assert stale.status_code == 409
    assert owner.get("/ticket-templates/").data["count"] == 1


def test_a_business_registered_before_gets_its_template_when_needed(owner: Actor) -> None:
    with acting_as(owner.tenant_id):
        TicketTemplate.all_objects.update(is_default=False, name="Anterior")
        created = services.default_template()
        assert services.default_template().id == created.id
        assert TicketTemplate.objects.filter(is_default=True).count() == 1


def test_a_template_with_an_unknown_variable_is_rejected(owner: Actor) -> None:
    (template,) = owner.get("/ticket-templates/").data["results"]

    response = owner.patch(
        f"/ticket-templates/{template['id']}/", {"body": "{{folio}} {{telefono}}"}
    )

    assert response.status_code == 400
    assert "telefono" in str(response.data["fields"]["body"])


def test_templates_are_neither_created_nor_deleted(owner: Actor) -> None:
    (template,) = owner.get("/ticket-templates/").data["results"]

    # Ni el propietario: esas acciones no tienen permiso que las abra.
    assert owner.post("/ticket-templates/", {"name": "Otra", "body": "x"}).status_code == 403
    assert owner.delete(f"/ticket-templates/{template['id']}/").status_code in (403, 405)
    assert owner.get("/ticket-templates/", include_inactive="true").data["count"] == 1


def test_the_preview_uses_the_draft_and_saves_nothing(owner: Actor) -> None:
    saved = owner.post("/ticket-previews/", {})
    draft = owner.post("/ticket-previews/", {"header": "", "body": "{{total}}", "footer": None})

    assert saved.status_code == draft.status_code == 200
    assert "Papelería La Central" in saved.data["text"]
    assert draft.data["text"] == "$146.50"
    assert owner.post("/ticket-previews/", {"body": "{{x}}"}).status_code == 400
    (template,) = owner.get("/ticket-templates/").data["results"]
    assert (template["body"], template["version"]) == (rendering.DEFAULT_BODY, 1)


def test_a_name_that_looks_like_a_variable_is_printed_as_is(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller, name="{{total}}")
    with django_capture_on_commit_callbacks(execute=True):
        _sell(seller, customer)

    assert "Hola, {{total}}." in gateway.sent[0].text


# --- Reenvío manual -----------------------------------------------------------------------


def test_a_manual_resend_is_a_separate_delivery_and_ignores_the_window(
    seller: Actor, gateway: FakeGateway, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    charged_at = (timezone.now() - timedelta(days=3)).isoformat()
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer, occurred_at=charged_at)
    key = {"Idempotency-Key": str(uuid.uuid4())}

    with django_capture_on_commit_callbacks(execute=True):
        created = seller.post("/ticket-deliveries/", {"sale_id": sale}, **key)
    again = seller.post("/ticket-deliveries/", {"sale_id": sale}, **key)

    assert (created.status_code, again.status_code) == (201, 200)
    assert again.data["id"] == created.data["id"]
    automatic, manual = _deliveries(seller, sale)
    assert (automatic.is_manual, automatic.omission_reason_id) == (False, OMITTED_LATE_SALE)
    assert (manual.is_manual, manual.state_id) == (True, DELIVERY_SENT)
    assert manual.created_by == seller.user_id
    assert len(gateway.sent) == 1


@pytest.mark.parametrize(
    ("customer", "reason"),
    [
        ({"phone": None}, "sin_telefono"),
        ({"accepts_whatsapp": False}, "sin_consentimiento"),
    ],
)
def test_a_manual_resend_that_cannot_leave_says_why(
    seller: Actor, customer: dict[str, Any], reason: str
) -> None:
    sale = _sell(seller, _customer(seller, **customer))

    response = seller.post("/ticket-deliveries/", {"sale_id": sale})

    assert response.status_code == 422
    assert response.data["code"] == "envio_no_posible"
    assert response.data["data"] == {"reason": reason}
    assert _deliveries(seller, sale) == []


def test_a_cancelled_or_unknown_sale_cannot_be_resent(seller: Actor) -> None:
    sale = _sell(seller, _customer(seller))
    seller.post(f"/sales/{sale}/cancel/", {"reason": "Se arrepintió"})

    cancelled = seller.post("/ticket-deliveries/", {"sale_id": sale})
    unknown = seller.post("/ticket-deliveries/", {"sale_id": str(uuid.uuid7())})

    assert cancelled.data["data"] == {"reason": "venta_cancelada"}
    assert unknown.status_code == 404


def test_a_ticket_on_its_way_is_not_resent(seller: Actor) -> None:
    sale = _sell(seller, _customer(seller))
    _queue(seller, sale)

    response = seller.post("/ticket-deliveries/", {"sale_id": sale})

    assert (response.status_code, response.data["code"]) == (409, "envio_en_curso")
    assert _only_delivery(seller, sale).state_id == DELIVERY_PENDING


def test_a_person_only_resends_from_their_branches(seller: Actor) -> None:
    cashier = testing.invite(seller, "caja@example.com", ROLE_CASHIER)
    sale = _sell(seller, _customer(seller))
    other = seller.post("/branches/", {"name": "Norte", "code": "norte", "time_zone_id": 1}).data
    member = next(
        row for row in seller.get("/members/").data["results"] if row["email"] == cashier.email
    )
    limited = seller.patch(
        f"/members/{member['id']}/", {"all_branches": False, "branch_ids": [other["id"]]}
    )
    assert limited.status_code == 200, limited.data

    response = cashier.post("/ticket-deliveries/", {"sale_id": sale})

    assert (response.status_code, response.data["code"]) == (403, "sucursal_no_permitida")
    assert _deliveries(seller, sale) == []


# --- Permisos y aislamiento -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "template", "sees", "sends"),
    [
        (ROLE_ADMIN, True, True, True),
        (ROLE_MANAGER, False, True, True),
        (ROLE_CASHIER, False, True, True),
        (ROLE_VIEWER, False, True, False),
        (ROLE_WAREHOUSE, False, False, False),
    ],
)
def test_each_role_gets_only_what_it_needs(
    seller: Actor, role: str, template: bool, sees: bool, sends: bool
) -> None:
    sale = _sell(seller, _customer(seller))
    (stored,) = seller.get("/ticket-templates/").data["results"]
    person = testing.invite(seller, "persona@example.com", role)

    def allowed(status_code: int) -> bool:
        return status_code != 403

    assert allowed(person.get("/ticket-templates/").status_code) is template
    assert allowed(person.post("/ticket-previews/", {}).status_code) is template
    edit = person.patch(f"/ticket-templates/{stored['id']}/", {"name": "Otro"})
    assert allowed(edit.status_code) is template
    assert allowed(person.get("/ticket-deliveries/").status_code) is sees
    assert allowed(person.post("/ticket-deliveries/", {"sale_id": sale}).status_code) is sends


def test_a_business_never_sees_or_resends_the_tickets_of_another(
    seller: Actor, other_owner: Actor, django_capture_on_commit_callbacks: OnCommit
) -> None:
    customer = _customer(seller)
    with django_capture_on_commit_callbacks(execute=True):
        sale = _sell(seller, customer)
    delivery = _only_delivery(seller, sale)
    (template,) = seller.get("/ticket-templates/").data["results"]

    assert other_owner.get("/ticket-deliveries/").data["count"] == 0
    assert other_owner.get(f"/ticket-deliveries/{delivery.id}/").status_code == 404
    assert other_owner.post("/ticket-deliveries/", {"sale_id": sale}).status_code == 404
    assert other_owner.get(f"/ticket-templates/{template['id']}/").status_code == 404
    with acting_as(other_owner.tenant_id):
        assert TicketDeliveryContent.all_objects.count() == 0
        assert services.sweep_pending() == 0
    assert services.send_delivery(other_owner.tenant_id, delivery.id) is None


# --- Configuración ----------------------------------------------------------------------------


def test_an_unknown_gateway_is_a_configuration_error(settings: Any) -> None:
    settings.WHATSAPP_GATEWAY = "inventado"

    with pytest.raises(ImproperlyConfigured, match="logging"):
        gateways.configured_gateway()
