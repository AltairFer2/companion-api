"""Eventos de dominio: se escriben en la transacción del cambio y se entregan una vez."""

import uuid
from collections import defaultdict

import pytest

from common import events
from common.constants import EVENT_FAILED, EVENT_PENDING, EVENT_PUBLISHED
from common.models import PendingEvent
from common.testing import Actor, acting_as

pytestmark = pytest.mark.django_db


@pytest.fixture
def received(monkeypatch: pytest.MonkeyPatch) -> list[PendingEvent]:
    """Suscribe un receptor de prueba sin dejar rastro para las demás pruebas."""
    monkeypatch.setattr(events, "_handlers", defaultdict(list))
    inbox: list[PendingEvent] = []
    events.subscribe(events.SALE_COMPLETED)(inbox.append)
    return inbox


def _publish(owner: Actor) -> PendingEvent:
    with acting_as(owner.tenant_id, owner.user_id):
        return events.publish(events.SALE_COMPLETED, uuid.uuid7(), {"id_venta": str(uuid.uuid7())})


def test_publishing_leaves_the_event_pending(owner: Actor, received: list[PendingEvent]) -> None:
    event = _publish(owner)

    assert event.state_id == EVENT_PENDING
    assert event.tenant_id == owner.tenant_id
    assert received == []


def test_an_event_is_delivered_only_once(owner: Actor, received: list[PendingEvent]) -> None:
    event = _publish(owner)

    assert events.deliver(owner.tenant_id, event.id) is True
    assert events.deliver(owner.tenant_id, event.id) is True

    assert [delivered.id for delivered in received] == [event.id]
    with acting_as(owner.tenant_id):
        stored = PendingEvent.objects.get(pk=event.id)
    assert stored.state_id == EVENT_PUBLISHED
    assert stored.attempts == 1
    assert stored.published_at is not None


def test_a_failing_subscriber_leaves_the_event_to_retry(
    owner: Actor, received: list[PendingEvent]
) -> None:
    def explode(event: PendingEvent) -> None:
        raise ValueError("dato sensible que no debe guardarse")

    events.subscribe(events.SALE_COMPLETED)(explode)
    event = _publish(owner)

    for attempt in range(1, events.MAX_ATTEMPTS + 1):
        assert events.deliver(owner.tenant_id, event.id) is False
        with acting_as(owner.tenant_id):
            stored = PendingEvent.objects.get(pk=event.id)
        assert stored.attempts == attempt
        assert stored.last_error == "ValueError"

    assert stored.state_id == EVENT_FAILED
    assert events.deliver(owner.tenant_id, event.id) is False


def test_an_event_of_another_business_cannot_be_delivered(
    owner: Actor, other_owner: Actor, received: list[PendingEvent]
) -> None:
    event = _publish(owner)

    assert events.deliver(other_owner.tenant_id, event.id) is False
    assert received == []


def test_unknown_event_types_cannot_be_subscribed() -> None:
    with pytest.raises(ValueError, match="desconocido"):
        events.subscribe("inventado.evento")
