"""API pública del módulo `finance`: créditos a clientes.

Un crédito se otorga a un cliente con el crédito activo, desde una venta pagada
a crédito o directo. Lleva un plazo (número de pagos con su frecuencia, o una
fecha límite) y, si el negocio la usa, una tasa fija de 2 % a 30 % que se suma
una sola vez al importe. Los abonos solo se agregan; el saldo es el total menos
los abonos.
"""

import calendar
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import (
    Case,
    Count,
    DecimalField,
    F,
    OuterRef,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from common import catalogs, events, tenancy
from common.errors import DomainError
from common.services import BaseService
from modules.customers import services as customers
from modules.finance.models import (
    CREDIT_ACTIVE,
    CREDIT_CANCELLED,
    CREDIT_PAID,
    FREQUENCY_BIWEEKLY,
    FREQUENCY_MONTHLY,
    FREQUENCY_WEEKLY,
    TERM_DEADLINE,
    TERM_PAYMENTS,
    Credit,
    CreditPayment,
    ScheduledPayment,
)
from modules.iam import services as iam

MIN_RATE = Decimal(2)
MAX_RATE = Decimal(30)
NO_RATE = Decimal(0)
MAX_PAYMENTS = 60
FOLIO_PREFIX = "C"
FOLIO_DIGITS = 6
CENT = Decimal("0.01")
ZERO = Decimal(0)
PAYMENT_TYPE_CREDIT = 5  # cat_tipo_metodo_pago: un abono no se paga con otro crédito.
FREQUENCY_DAYS = {FREQUENCY_WEEKLY: 7, FREQUENCY_BIWEEKLY: 15}


# --- Errores --------------------------------------------------------------------


class CreditNotEnabledError(DomainError):
    default_code = "credito_no_activo"
    default_detail = "El cliente no tiene el crédito activo."


class CreditLimitExceededError(DomainError):
    default_code = "limite_de_credito_excedido"
    default_detail = "El crédito rebasa el límite del cliente."


class InvalidRateError(DomainError):
    default_code = "tasa_invalida"
    default_detail = "La tasa del crédito va de 2 % a 30 %, o 0 si no lleva tasa."


class InvalidTermsError(DomainError):
    default_code = "plazo_invalido"
    default_detail = "El plazo del crédito no es válido."


class CreditNotActiveError(DomainError):
    status_code = 409
    default_code = "credito_no_vigente"
    default_detail = "El crédito ya está liquidado o cancelado."


class PaymentTooLargeError(DomainError):
    default_code = "abono_mayor_al_saldo"
    default_detail = "El abono es mayor que el saldo del crédito."


class InvalidPaymentTypeError(DomainError):
    default_code = "forma_de_abono_invalida"
    default_detail = "Esa forma de pago no sirve para abonar."


class CreditHasPaymentsError(DomainError):
    status_code = 409
    default_code = "credito_con_abonos"
    default_detail = "El crédito ya tiene abonos: no se puede cancelar."


# --- Plazo, interés y calendario ---------------------------------------------------


@dataclass(frozen=True)
class CreditTerms:
    """Plazo acordado con el cliente: pagos con su frecuencia, o una fecha límite."""

    term_type_id: int
    number_of_payments: int | None = None
    frequency_id: int | None = None
    deadline: date | None = None

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> CreditTerms:
        return cls(
            term_type_id=data["term_type_id"],
            number_of_payments=data.get("number_of_payments"),
            frequency_id=data.get("frequency_id"),
            deadline=data.get("deadline"),
        )


def validate_rate(rate: Decimal) -> Decimal:
    """0 si el crédito no lleva tasa; si la lleva, de 2 % a 30 %."""
    if rate != NO_RATE and not MIN_RATE <= rate <= MAX_RATE:
        raise InvalidRateError()
    return rate.quantize(CENT)


def interest_for(amount: Decimal, rate: Decimal) -> Decimal:
    """Interés fijo: un porcentaje del importe, calculado una sola vez."""
    return (amount * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def _add_months(start: date, months: int) -> date:
    """Misma fecha, `months` meses después. Si el mes es más corto, su último día."""
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _due_date(start: date, frequency_id: int, number: int) -> date:
    if frequency_id == FREQUENCY_MONTHLY:
        return _add_months(start, number)
    return start + timedelta(days=FREQUENCY_DAYS[frequency_id] * number)


def schedule_for(
    total: Decimal, start: date, terms: CreditTerms
) -> list[tuple[int, date, Decimal]]:
    """Número, fecha y monto de cada pago. El último absorbe los centavos del reparto."""
    if terms.term_type_id == TERM_DEADLINE:
        if terms.deadline is None or terms.deadline < start:
            raise InvalidTermsError("La fecha límite no puede ser anterior a la fecha del crédito.")
        if terms.number_of_payments is not None or terms.frequency_id is not None:
            raise InvalidTermsError("Con fecha límite no se indican pagos ni frecuencia.")
        return [(1, terms.deadline, total)]
    if terms.term_type_id != TERM_PAYMENTS:
        raise InvalidTermsError()
    count = terms.number_of_payments
    if count is None or not 1 <= count <= MAX_PAYMENTS:
        raise InvalidTermsError(f"El número de pagos va de 1 a {MAX_PAYMENTS}.")
    if terms.frequency_id not in (FREQUENCY_WEEKLY, FREQUENCY_BIWEEKLY, FREQUENCY_MONTHLY):
        raise InvalidTermsError("Indica si los pagos son semanales, quincenales o mensuales.")
    if total / count < CENT:
        raise InvalidTermsError("Cada pago debe ser de al menos un centavo.")
    each = (total / count).quantize(CENT, rounding=ROUND_DOWN)
    amounts = [each] * (count - 1) + [total - each * (count - 1)]
    return [
        (number, _due_date(start, terms.frequency_id, number), amount)
        for number, amount in enumerate(amounts, start=1)
    ]


# --- Saldos ------------------------------------------------------------------------


def paid_amount(credit: Credit) -> Decimal:
    total = CreditPayment.objects.filter(credit=credit).aggregate(total=Sum("amount"))["total"]
    return total or ZERO


def balance(credit: Credit) -> Decimal:
    """Lo que falta por pagar. Un crédito cancelado no debe nada."""
    if credit.state_id == CREDIT_CANCELLED:
        return ZERO
    return credit.total - paid_amount(credit)


def customer_debt(customer_id: uuid.UUID) -> Decimal:
    """Suma de los saldos de los créditos vigentes del cliente."""
    active = Credit.objects.filter(customer_id=customer_id, state_id=CREDIT_ACTIVE)
    granted = active.aggregate(total=Sum("total"))["total"] or ZERO
    paid = (
        CreditPayment.objects.filter(credit__in=active).aggregate(total=Sum("amount"))["total"]
        or ZERO
    )
    return granted - paid


@dataclass(frozen=True)
class CustomerCredit:
    """Créditos no cancelados del cliente: lo que llevó, lo que abonó y lo que debe."""

    amount: Decimal
    interest: Decimal
    paid: Decimal
    balance: Decimal


def customer_credit(customer_id: uuid.UUID) -> CustomerCredit:
    credits = Credit.objects.filter(customer_id=customer_id).exclude(state_id=CREDIT_CANCELLED)
    sums = credits.aggregate(amount=Sum("amount"), interest=Sum("interest"))
    paid = (
        CreditPayment.objects.filter(credit__in=credits).aggregate(total=Sum("amount"))["total"]
        or ZERO
    )
    return CustomerCredit(
        amount=sums["amount"] or ZERO,
        interest=sums["interest"] or ZERO,
        paid=paid,
        balance=customer_debt(customer_id),
    )


def _sum_by_customer(queryset: QuerySet[Any], field: str, customer_field: str) -> Subquery:
    """Suma de `field` por cliente, para anotarla en la lista de clientes."""
    totals = (
        queryset.filter(**{customer_field: OuterRef("pk")})
        .order_by()
        .values(customer_field)
        .annotate(total=Sum(field))
        .values("total")
    )
    return Subquery(totals, output_field=_money_field())


def _money_field() -> DecimalField[Decimal, Decimal]:
    return DecimalField(max_digits=14, decimal_places=2)


def credit_accounts() -> QuerySet[Any]:
    """Clientes con el crédito activo, con lo que deben y lo que aún pueden deber."""
    active = Credit.objects.filter(state_id=CREDIT_ACTIVE)
    money = _money_field()
    zero = Value(ZERO, output_field=money)
    granted = Coalesce(_sum_by_customer(active, "total", "customer_id"), zero)
    paid = Coalesce(
        _sum_by_customer(
            CreditPayment.objects.filter(credit__state_id=CREDIT_ACTIVE),
            "amount",
            "credit__customer_id",
        ),
        zero,
    )
    count = (
        active.filter(customer_id=OuterRef("pk"))
        .order_by()
        .values("customer_id")
        .annotate(total=Count("id"))
        .values("total")
    )
    return customers.credit_accounts().annotate(
        balance=granted - paid,
        active_credits=Coalesce(Subquery(count), Value(0)),
        available=Case(
            When(credit_limit=0, then=Value(None, output_field=money)),
            default=Greatest(F("credit_limit") - F("balance"), zero),
            output_field=money,
        ),
    )


# --- Otorgar -----------------------------------------------------------------------


def _current_branch() -> uuid.UUID | None:
    device_id = tenancy.current().device_id
    return iam.device_branch(device_id) if device_id is not None else None


def _lock_credits() -> None:
    """Los créditos del negocio se otorgan de uno en uno: así dos a la vez no
    rebasan juntos el límite del cliente ni toman el mismo folio. El candado dura
    lo que la transacción."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            [f"credito:{tenancy.current_tenant_id()}"],
        )


def _next_folio() -> tuple[int, str]:
    """Consecutivo del negocio: C-000001. Quien lo pide ya tiene el candado de los créditos."""
    last = Credit.all_objects.order_by("-sequence").values_list("sequence", flat=True).first()
    sequence = (last or 0) + 1
    return sequence, f"{FOLIO_PREFIX}-{sequence:0{FOLIO_DIGITS}d}"


def _settings_to_owe(customer_id: uuid.UUID) -> customers.CreditSettings:
    settings = customers.credit_settings(customer_id)
    if not settings.enabled:
        raise CreditNotEnabledError(f"{settings.name} no tiene el crédito activo.")
    return settings


def _ensure_within_limit(
    customer_id: uuid.UUID, settings: customers.CreditSettings, total: Decimal
) -> None:
    """El límite es lo más que el cliente puede deber, y lo que debe lleva el interés:
    por eso el crédito nuevo cuenta con el suyo."""
    if settings.limit == ZERO:
        return
    debt = customer_debt(customer_id)
    if debt + total > settings.limit:
        available = max(settings.limit - debt, ZERO)
        raise CreditLimitExceededError(
            f"El crédito de ${total:,.2f} rebasa el límite de {settings.name}: "
            f"le quedan ${available:,.2f}."
        )


@transaction.atomic
def grant_credit(
    *,
    customer_id: uuid.UUID,
    amount: Decimal,
    concept: str,
    terms: CreditTerms,
    rate: Decimal | None = None,
    sale_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    granted_at: datetime | None = None,
) -> Credit:
    """Otorga un crédito con su calendario y deja pendiente el evento `credito.otorgado`.

    `granted_at` es cuándo se acordó: una venta cobrada sin conexión sube después,
    y su crédito y su calendario cuentan desde que se cobró. Sin él, es ahora.
    """
    # Antes de mirar lo que debe: quien llega después ve ya este crédito.
    _lock_credits()
    settings = _settings_to_owe(customer_id)
    # Sin tasa indicada se aplica la que el negocio fijó a ese cliente.
    applied_rate = validate_rate(settings.rate if rate is None else rate)
    interest = interest_for(amount, applied_rate)
    total = amount + interest
    _ensure_within_limit(customer_id, settings, total)
    granted_at = granted_at or timezone.now()
    schedule = schedule_for(total, timezone.localdate(granted_at), terms)
    sequence, folio = _next_folio()
    credit: Credit = Credit.objects.create(
        branch_id=branch_id or _current_branch(),
        customer_id=customer_id,
        sale_id=sale_id,
        folio=folio,
        sequence=sequence,
        concept=concept,
        amount=amount,
        rate=applied_rate,
        interest=interest,
        total=total,
        term_type_id=terms.term_type_id,
        number_of_payments=terms.number_of_payments,
        frequency_id=terms.frequency_id,
        deadline=schedule[-1][1],
        granted_at=granted_at,
    )
    for number, due_date, scheduled_amount in schedule:
        ScheduledPayment.objects.create(
            credit=credit, number=number, due_date=due_date, amount=scheduled_amount
        )
    events.publish(events.CREDIT_GRANTED, credit.id, {"id_credito": str(credit.id)})
    return credit


class CreditService(BaseService[Credit]):
    """Créditos. Se otorgan, se abonan y, sin abonos, se cancelan: no se editan."""

    model = Credit

    def create(self, data: Mapping[str, Any]) -> Credit:
        return grant_credit(
            customer_id=data["customer_id"],
            amount=data["amount"],
            concept=data["concept"],
            terms=CreditTerms.from_data(data),
            rate=data.get("rate"),
        )

    @transaction.atomic
    def cancel(self, instance: Credit, reason: str) -> Credit:
        credit: Credit = Credit.all_objects.select_for_update().get(pk=instance.pk)
        if credit.state_id != CREDIT_ACTIVE:
            raise CreditNotActiveError()
        if CreditPayment.objects.filter(credit=credit).exists():
            raise CreditHasPaymentsError()
        cancelled = self.update(
            credit,
            {
                "state_id": CREDIT_CANCELLED,
                "cancelled_at": timezone.now(),
                "cancellation_reason": reason,
            },
        )
        events.publish(events.CREDIT_CANCELLED, credit.id, {"id_credito": str(credit.id)})
        return cancelled


def cancel_credits_of_sale(sale_id: uuid.UUID, reason: str) -> None:
    """Cancelar una venta a crédito cancela su crédito, si aún no tiene abonos."""
    service = CreditService()
    for credit in Credit.objects.filter(sale_id=sale_id, state_id=CREDIT_ACTIVE):
        service.cancel(credit, reason)


# --- Abonos ------------------------------------------------------------------------


def _ensure_payment_type(payment_type_id: int) -> None:
    known = catalogs.by_id(catalogs.PAYMENT_TYPES)
    if payment_type_id not in known or payment_type_id == PAYMENT_TYPE_CREDIT:
        raise InvalidPaymentTypeError()


@transaction.atomic
def record_payment(
    credit: Credit,
    *,
    amount: Decimal,
    payment_type_id: int,
    reference: str | None = None,
    notes: str | None = None,
) -> CreditPayment:
    """Registra un abono. Si cubre el saldo, el crédito queda liquidado."""
    _ensure_payment_type(payment_type_id)
    locked: Credit = Credit.all_objects.select_for_update().get(pk=credit.pk)
    if locked.state_id != CREDIT_ACTIVE:
        raise CreditNotActiveError()
    previous = balance(locked)
    if amount > previous:
        raise PaymentTooLargeError(f"El saldo es de ${previous:,.2f}.")
    last = (
        CreditPayment.objects.filter(credit=locked)
        .order_by("-sequence")
        .values_list("sequence", flat=True)
        .first()
    )
    now = timezone.now()
    payment: CreditPayment = CreditPayment.objects.create(
        branch_id=_current_branch(),
        credit=locked,
        payment_type_id=payment_type_id,
        sequence=(last or 0) + 1,
        amount=amount,
        previous_balance=previous,
        new_balance=previous - amount,
        reference=reference or None,
        notes=notes or None,
        occurred_at=now,
    )
    if payment.new_balance == ZERO:
        CreditService().update(locked, {"state_id": CREDIT_PAID, "paid_at": now})
    events.publish(
        events.CREDIT_PAYMENT_RECORDED,
        payment.id,
        {"id_credito": str(locked.id), "id_abono": str(payment.id)},
    )
    return payment
