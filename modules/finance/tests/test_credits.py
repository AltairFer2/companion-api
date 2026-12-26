"""Crédito a clientes: otorgarlo, abonarlo, su ticket y sus reglas."""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.utils import timezone

from common import testing
from common.events import CREDIT_GRANTED, CREDIT_PAYMENT_RECORDED, EVENT_TYPE_IDS
from common.permissions import ROLE_CASHIER, ROLE_MANAGER, ROLE_WAREHOUSE
from common.testing import Actor, acting_as
from modules.finance import services

pytestmark = pytest.mark.django_db

TERM_PAYMENTS = 1
TERM_DEADLINE = 2
WEEKLY = 1
BIWEEKLY = 2
MONTHLY = 3
CASH = 1
TRANSFER = 3
CREDIT_PAYMENT_TYPE = 5
STATE_ACTIVE = 1
STATE_PAID = 2
STATE_CANCELLED = 3


def _customer(owner: Actor, *, enabled: bool = True, limit: str = "0") -> str:
    response = owner.post(
        "/customers/",
        {"name": "Ana López", "credit_enabled": enabled, "credit_limit": limit},
    )
    assert response.status_code == 201, response.data
    return str(response.data["id"])


def _grant(actor: Actor, customer_id: str, **overrides: Any) -> Any:
    body = {
        "customer_id": customer_id,
        "amount": "1000.00",
        "concept": "Útiles escolares",
        "term_type_id": TERM_PAYMENTS,
        "number_of_payments": 4,
        "frequency_id": BIWEEKLY,
        **overrides,
    }
    return actor.post("/credits/", body)


# --- Otorgar ---------------------------------------------------------------------


def test_a_credit_with_rate_shows_interest_total_and_schedule(owner: Actor) -> None:
    customer = _customer(owner)

    response = _grant(owner, customer, rate="10")

    assert response.status_code == 201, response.data
    credit = response.data
    assert credit["folio"] == "C-000001"
    assert credit["customer_name"] == "Ana López"
    assert (credit["amount"], credit["rate"], credit["interest"], credit["total"]) == (
        "1000.00",
        "10.00",
        "100.00",
        "1100.00",
    )
    assert (credit["paid"], credit["balance"], credit["state_id"]) == (
        Decimal(0),
        Decimal("1100.00"),
        STATE_ACTIVE,
    )
    today = timezone.localdate()
    assert [(row["number"], row["amount"]) for row in credit["schedule"]] == [
        (1, "275.00"),
        (2, "275.00"),
        (3, "275.00"),
        (4, "275.00"),
    ]
    assert credit["schedule"][0]["due_date"] == (today + timedelta(days=15)).isoformat()
    assert credit["deadline"] == (today + timedelta(days=60)).isoformat()


def test_the_last_payment_absorbs_the_cents(owner: Actor) -> None:
    customer = _customer(owner)

    credit = _grant(owner, customer, amount="100.00", number_of_payments=3).data

    assert [row["amount"] for row in credit["schedule"]] == ["33.33", "33.33", "33.34"]


def test_a_deadline_credit_is_one_payment_for_the_total(owner: Actor) -> None:
    customer = _customer(owner)
    deadline = timezone.localdate() + timedelta(days=30)

    credit = _grant(
        owner,
        customer,
        term_type_id=TERM_DEADLINE,
        number_of_payments=None,
        frequency_id=None,
        deadline=deadline.isoformat(),
    ).data

    assert credit["schedule"] == [
        {"number": 1, "due_date": deadline.isoformat(), "amount": "1000.00"}
    ]
    assert credit["rate"] == "0.00"


@pytest.mark.parametrize("rate", ["1", "1.99", "30.01"])
def test_the_rate_goes_from_two_to_thirty_percent(owner: Actor, rate: str) -> None:
    customer = _customer(owner)

    response = _grant(owner, customer, rate=rate)

    assert response.status_code in (400, 422)


def test_the_customer_rate_applies_when_none_is_given(owner: Actor) -> None:
    customer = _customer(owner)
    other = _customer(owner)
    assert owner.patch(f"/customers/{customer}/", {"credit_rate": "5"}).status_code == 200

    credit = _grant(owner, customer).data
    without_rate = _grant(owner, customer, rate="0").data
    other_credit = _grant(owner, other).data

    assert (credit["rate"], credit["interest"], credit["total"]) == ("5.00", "50.00", "1050.00")
    assert without_rate["total"] == "1000.00"
    # Cada cliente lleva su propia tasa: el otro no tiene.
    assert other_credit["total"] == "1000.00"


def test_monthly_payments_keep_the_day_or_take_the_last_of_the_month() -> None:
    terms = services.CreditTerms(TERM_PAYMENTS, number_of_payments=3, frequency_id=MONTHLY)

    schedule = services.schedule_for(Decimal("300"), date(2027, 1, 31), terms)

    assert [due for _, due, _ in schedule] == [
        date(2027, 2, 28),
        date(2027, 3, 31),
        date(2027, 4, 30),
    ]


def test_only_a_customer_with_credit_enabled_can_owe(owner: Actor) -> None:
    customer = _customer(owner, enabled=False)

    response = _grant(owner, customer)

    assert response.status_code == 422
    assert response.data["code"] == "credito_no_activo"


def test_the_credit_limit_counts_what_the_customer_already_owes(owner: Actor) -> None:
    customer = _customer(owner, limit="1500")
    _grant(owner, customer)

    over = _grant(owner, customer, amount="600.00")
    within = _grant(owner, customer, amount="500.00")

    assert over.status_code == 422
    assert over.data["code"] == "limite_de_credito_excedido"
    assert within.status_code == 201


def test_the_credit_limit_counts_the_interest_of_the_new_credit(owner: Actor) -> None:
    # Con 10 % de tasa, mil pesos son 1,100.00 de deuda: caben justos o no caben.
    exact = _customer(owner, limit="1100")
    short = _customer(owner, limit="1099.99")

    within = _grant(owner, exact, rate="10")
    over = _grant(owner, short, rate="10")

    assert within.status_code == 201, within.data
    assert over.status_code == 422
    assert over.data["code"] == "limite_de_credito_excedido"
    assert over.data["message"] == (
        "El crédito de $1,100.00 rebasa el límite de Ana López: le quedan $1,099.99."
    )
    assert owner.get("/credits/", customer_id=short).data["count"] == 0


def _holds_the_credits_lock(tenant_id: uuid.UUID) -> bool:
    """Si esta conexión tiene tomado el candado de los créditos del negocio."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_locks"
            " WHERE locktype = 'advisory' AND granted AND pid = pg_backend_pid()"
            " AND ((classid::bigint << 32) | objid::bigint) = hashtextextended(%s, 0)",
            [f"credito:{tenant_id}"],
        )
        (held,) = cursor.fetchone()
    return bool(held)


def test_the_credits_are_locked_before_the_limit_is_checked(
    owner: Actor, monkeypatch: pytest.MonkeyPatch
) -> None:
    customer = _customer(owner, limit="5000")
    check_limit = services._ensure_within_limit
    locked_when_checked: list[bool] = []

    def watched(*args: Any) -> None:
        locked_when_checked.append(_holds_the_credits_lock(owner.tenant_id))
        check_limit(*args)

    monkeypatch.setattr(services, "_ensure_within_limit", watched)
    locked_before = _holds_the_credits_lock(owner.tenant_id)

    response = _grant(owner, customer)

    assert response.status_code == 201, response.data
    # Si el límite se mirara sin candado, dos créditos a la vez lo rebasarían juntos.
    assert (locked_before, locked_when_checked) == (False, [True])


def test_a_credit_agreed_earlier_counts_from_that_day(owner: Actor) -> None:
    customer = uuid.UUID(_customer(owner))
    # Casi medianoche de aquí: en UTC ya es el día siguiente, y el día que cuenta es el de aquí.
    agreed = timezone.make_aware(datetime(2026, 1, 10, 23, 30))
    weekly = services.CreditTerms(TERM_PAYMENTS, number_of_payments=3, frequency_id=WEEKLY)
    same_day = services.CreditTerms(TERM_DEADLINE, deadline=date(2026, 1, 10))

    with acting_as(owner.tenant_id, owner.user_id):
        in_payments = services.grant_credit(
            customer_id=customer,
            amount=Decimal("300.00"),
            concept="Venta de antes",
            terms=weekly,
            branch_id=owner.branch_id,
            granted_at=agreed,
        )
        by_deadline = services.grant_credit(
            customer_id=customer,
            amount=Decimal("50.00"),
            concept="Venta de antes",
            terms=same_day,
            branch_id=owner.branch_id,
            granted_at=agreed,
        )
        # Sin esa fecha el crédito es de hoy, y una fecha límite pasada no vale.
        with pytest.raises(services.InvalidTermsError):
            services.grant_credit(
                customer_id=customer,
                amount=Decimal("50.00"),
                concept="Venta de hoy",
                terms=same_day,
                branch_id=owner.branch_id,
            )

    credit = owner.get(f"/credits/{in_payments.id}/").data
    assert timezone.localtime(in_payments.granted_at) == agreed
    assert [row["due_date"] for row in credit["schedule"]] == [
        "2026-01-17",
        "2026-01-24",
        "2026-01-31",
    ]
    assert credit["deadline"] == "2026-01-31"
    assert by_deadline.deadline == date(2026, 1, 10)


@pytest.mark.parametrize(
    "terms",
    [
        {"number_of_payments": None},
        {"frequency_id": None},
        {"number_of_payments": 0},
        {"term_type_id": TERM_DEADLINE, "number_of_payments": None, "frequency_id": None},
        {"term_type_id": TERM_DEADLINE, "deadline": "2020-01-01"},
    ],
)
def test_invalid_terms_are_rejected(owner: Actor, terms: dict[str, Any]) -> None:
    customer = _customer(owner)

    response = _grant(owner, customer, **terms)

    assert response.status_code in (400, 422)
    assert owner.get("/credits/").data["count"] == 0


# --- Abonos ----------------------------------------------------------------------


def test_payments_lower_the_balance_until_the_credit_is_paid(owner: Actor) -> None:
    customer = _customer(owner)
    credit = _grant(owner, customer, rate="10").data

    first = owner.post(f"/credits/{credit['id']}/pay/", {"amount": "300", "payment_type_id": CASH})
    too_much = owner.post(
        f"/credits/{credit['id']}/pay/", {"amount": "900", "payment_type_id": CASH}
    )
    last = owner.post(
        f"/credits/{credit['id']}/pay/",
        {"amount": "800", "payment_type_id": TRANSFER, "reference": "SPEI 123"},
    )
    after = owner.post(f"/credits/{credit['id']}/pay/", {"amount": "1", "payment_type_id": CASH})

    assert first.status_code == 201, first.data
    assert (first.data["previous_balance"], first.data["new_balance"]) == ("1100.00", "800.00")
    assert too_much.status_code == 422
    assert too_much.data["code"] == "abono_mayor_al_saldo"
    assert (last.data["sequence"], last.data["new_balance"]) == (2, "0.00")
    assert after.status_code == 409
    paid = owner.get(f"/credits/{credit['id']}/").data
    assert (paid["state_id"], paid["balance"], paid["paid"]) == (
        STATE_PAID,
        Decimal(0),
        Decimal("1100.00"),
    )
    assert paid["paid_at"] is not None


def test_a_payment_cannot_be_made_with_credit(owner: Actor) -> None:
    customer = _customer(owner)
    credit = _grant(owner, customer).data

    response = owner.post(
        f"/credits/{credit['id']}/pay/", {"amount": "10", "payment_type_id": CREDIT_PAYMENT_TYPE}
    )

    assert response.status_code == 422
    assert response.data["code"] == "forma_de_abono_invalida"


def test_the_ticket_is_transparent_and_highlights_the_payment(owner: Actor) -> None:
    customer = _customer(owner)
    credit = _grant(owner, customer, rate="10").data
    payment = owner.post(
        f"/credits/{credit['id']}/pay/", {"amount": "300", "payment_type_id": CASH}
    ).data

    granted = owner.get(f"/credits/{credit['id']}/ticket/").data
    paid = owner.get(f"/credits/{credit['id']}/ticket/", payment=payment["id"]).data

    assert granted["title"] == "Crédito otorgado"
    assert paid["title"] == "Abono registrado"
    assert "*Saldo:" in paid["text"]
    assert paid["text"] != granted["text"]
    assert paid["business"] == "Papelería La Central"
    assert paid["highlighted_payment"]["amount"] == Decimal("300.00")
    assert [row["status"] for row in paid["schedule"]] == [
        "pagado",
        "parcial",
        "pendiente",
        "pendiente",
    ]
    assert paid["next_payment"]["number"] == 2
    text = paid["text"]
    for expected in (
        "Abono #1: *$300.00* (Efectivo)",
        "Tasa fija: 10 % = $100.00",
        "*Total a pagar: $1,100.00*",
        "Plazo: 4 pagos quincenales",
        "*Saldo: $800.00*",
        "Próximo pago: $250.00",
    ):
        assert expected in text


def test_credit_events_are_left_for_the_whatsapp_tickets(owner: Actor) -> None:
    customer = _customer(owner)
    credit = _grant(owner, customer).data
    owner.post(f"/credits/{credit['id']}/pay/", {"amount": "10", "payment_type_id": CASH})

    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute("SELECT id_tipo_evento_fk FROM sis.sis_evento_pendiente ORDER BY creado_en")
        types = [row[0] for row in cursor.fetchall()]

    assert EVENT_TYPE_IDS[CREDIT_GRANTED] in types
    assert EVENT_TYPE_IDS[CREDIT_PAYMENT_RECORDED] in types


# --- Cancelación -------------------------------------------------------------------


def test_only_a_credit_without_payments_can_be_cancelled(owner: Actor) -> None:
    customer = _customer(owner)
    clean = _grant(owner, customer).data
    paid = _grant(owner, customer).data
    owner.post(f"/credits/{paid['id']}/pay/", {"amount": "10", "payment_type_id": CASH})

    cancelled = owner.post(f"/credits/{clean['id']}/cancel/", {"reason": "Se capturó mal"})
    refused = owner.post(f"/credits/{paid['id']}/cancel/", {"reason": "Ya no"})

    assert cancelled.status_code == 200
    assert (cancelled.data["state_id"], cancelled.data["balance"]) == (STATE_CANCELLED, Decimal(0))
    assert refused.status_code == 409
    assert refused.data["code"] == "credito_con_abonos"
    # Un crédito no se edita: no hay permiso para hacerlo.
    assert owner.put(f"/credits/{clean['id']}/", {"amount": "1"}).status_code in (403, 405)


# --- Permisos y aislamiento -------------------------------------------------------


def test_a_cashier_collects_but_does_not_decide_credit(owner: Actor) -> None:
    cashier = testing.invite(owner, "cajero@example.com", ROLE_CASHIER)
    manager = testing.invite(owner, "gerente@example.com", ROLE_MANAGER)
    customer = _customer(owner)
    credit = _grant(owner, customer).data

    enable = cashier.patch(f"/customers/{customer}/", {"credit_limit": "99999"})
    rename = cashier.patch(f"/customers/{customer}/", {"name": "Ana L."})
    grant = _grant(cashier, customer)
    pay = cashier.post(f"/credits/{credit['id']}/pay/", {"amount": "10", "payment_type_id": CASH})
    managed = manager.patch(f"/customers/{customer}/", {"credit_limit": "5000"})

    assert enable.status_code == 403
    assert rename.status_code == 200
    assert grant.status_code == 403
    assert pay.status_code == 201
    assert managed.status_code == 200


def test_credits_are_isolated_between_businesses(owner: Actor, other_owner: Actor) -> None:
    customer = _customer(owner)
    credit = _grant(owner, customer).data

    assert other_owner.get(f"/credits/{credit['id']}/").status_code == 404
    assert other_owner.get("/credits/").data["count"] == 0
    assert _grant(other_owner, customer).status_code == 404


# --- Cartera de crédito -------------------------------------------------------------


def test_credit_accounts_list_every_customer_with_credit_even_without_debt(
    owner: Actor, other_owner: Actor
) -> None:
    owing = _customer(owner, limit="2000")
    _customer(owner)  # Con crédito, sin deber nada y sin límite.
    owner.post("/customers/", {"name": "De contado"})
    _customer(other_owner)
    credit = _grant(owner, owing, rate="10").data
    owner.post(f"/credits/{credit['id']}/pay/", {"amount": "100", "payment_type_id": CASH})

    accounts = owner.get("/credit-accounts/").data["results"]

    assert len(accounts) == 2
    by_debt = sorted(accounts, key=lambda account: account["balance"], reverse=True)
    assert [
        (row["balance"], row["available"], row["active_credits"], row["credit_limit"])
        for row in by_debt
    ] == [("1000.00", "1000.00", 1, "2000.00"), ("0.00", None, 0, "0.00")]
    assert owner.get(f"/credit-accounts/{owing}/").data["balance"] == "1000.00"


def test_only_who_sees_credits_sees_the_accounts(owner: Actor) -> None:
    cashier = testing.invite(owner, "caja@example.com", ROLE_CASHIER)
    warehouse = testing.invite(owner, "almacen@example.com", ROLE_WAREHOUSE)

    assert cashier.get("/credit-accounts/").status_code == 200
    assert warehouse.get("/credit-accounts/").status_code == 403
