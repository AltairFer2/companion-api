"""Ticket de un crédito.

Muestra todo lo que el cliente debe saber, sin letras chicas: el importe, la
tasa y el interés en pesos, el total, el plazo, cada abono con el saldo que
dejó, el calendario con lo cubierto y lo vencido, y el próximo pago. El mismo
ticket sale al otorgar el crédito y con cada abono; su texto es el que se
manda por WhatsApp cuando el negocio tenga su cuenta vinculada (Fase 9).
"""

from dataclasses import asdict, dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Any

from django.utils import timezone

from common import catalogs, tenancy
from modules.customers import services as customers
from modules.finance.models import (
    CREDIT_CANCELLED,
    CREDIT_PAID,
    TERM_DEADLINE,
    Credit,
    CreditPayment,
)
from modules.finance.services import ZERO, balance
from modules.org import services as org

DATE_FORMAT = "%d/%m/%Y"
DATE_TIME_FORMAT = "%d/%m/%Y %H:%M"
FREQUENCY_NAMES = {1: "semanales", 2: "quincenales", 3: "mensuales"}

SCHEDULE_PAID = "pagado"
SCHEDULE_PARTIAL = "parcial"
SCHEDULE_PENDING = "pendiente"
SCHEDULE_OVERDUE = "vencido"


@dataclass(frozen=True)
class ScheduleLine:
    number: int
    due_date: date
    amount: Decimal
    covered: Decimal
    status: str


@dataclass(frozen=True)
class PaymentLine:
    number: int
    occurred_at: str
    payment_type: str
    amount: Decimal
    new_balance: Decimal


@dataclass(frozen=True)
class CreditTicket:
    title: str
    business: str
    folio: str
    customer: str
    concept: str
    granted_at: str
    amount: Decimal
    rate: Decimal
    interest: Decimal
    total: Decimal
    terms: str
    paid: Decimal
    balance: Decimal
    status: str
    payments: list[PaymentLine] = field(default_factory=list)
    schedule: list[ScheduleLine] = field(default_factory=list)
    next_payment: ScheduleLine | None = None
    highlighted_payment: PaymentLine | None = None
    text: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _money(value: Decimal) -> str:
    return f"${value:,.2f}"


def _terms(credit: Credit) -> str:
    deadline = credit.deadline.strftime(DATE_FORMAT)
    if credit.term_type_id == TERM_DEADLINE:
        return f"Un solo pago a más tardar el {deadline}"
    count = credit.number_of_payments or 0
    frequency = FREQUENCY_NAMES.get(credit.frequency_id or 0, "")
    payments = "1 pago" if count == 1 else f"{count} pagos {frequency}"
    return f"{payments}, el último el {deadline}"


def _schedule(credit: Credit, paid: Decimal, today: date) -> list[ScheduleLine]:
    """Reparte lo abonado sobre el calendario, en orden: así se ve qué está cubierto."""
    remaining = paid
    lines = []
    for scheduled in credit.schedule.all():
        covered = min(remaining, scheduled.amount)
        remaining -= covered
        if covered == scheduled.amount:
            status = SCHEDULE_PAID
        elif scheduled.due_date < today:
            status = SCHEDULE_OVERDUE
        elif covered > ZERO:
            status = SCHEDULE_PARTIAL
        else:
            status = SCHEDULE_PENDING
        lines.append(
            ScheduleLine(scheduled.number, scheduled.due_date, scheduled.amount, covered, status)
        )
    return lines


def _status(credit: Credit, schedule: list[ScheduleLine]) -> str:
    if credit.state_id == CREDIT_CANCELLED:
        return "Cancelado"
    if credit.state_id == CREDIT_PAID:
        return "Liquidado"
    if any(line.status == SCHEDULE_OVERDUE for line in schedule):
        return "Con pagos vencidos"
    return "Al corriente"


def _payment_lines(credit: Credit) -> list[PaymentLine]:
    types = catalogs.by_id(catalogs.PAYMENT_TYPES)
    return [
        PaymentLine(
            number=payment.sequence,
            occurred_at=timezone.localtime(payment.occurred_at).strftime(DATE_TIME_FORMAT),
            payment_type=types[payment.payment_type_id]["name"],
            amount=payment.amount,
            new_balance=payment.new_balance,
        )
        for payment in CreditPayment.objects.filter(credit=credit)
    ]


def build_ticket(credit: Credit, payment: CreditPayment | None = None) -> CreditTicket:
    """El ticket del crédito. Con un abono, ese abono va destacado al inicio."""
    paid = sum((line.amount for line in credit.payments.all()), ZERO)
    schedule = _schedule(credit, paid, timezone.localdate())
    payments = _payment_lines(credit)
    highlighted = next(
        (line for line in payments if payment and line.number == payment.sequence), None
    )
    is_open = credit.state_id not in (CREDIT_PAID, CREDIT_CANCELLED)
    next_payment = (
        next((line for line in schedule if line.status != SCHEDULE_PAID), None) if is_open else None
    )
    ticket = CreditTicket(
        title="Abono registrado" if highlighted else "Crédito otorgado",
        business=org.get_business(tenancy.current_tenant_id()).name,
        folio=credit.folio,
        customer=customers.customer_names([credit.customer_id]).get(credit.customer_id, ""),
        concept=credit.concept,
        granted_at=timezone.localtime(credit.granted_at).strftime(DATE_TIME_FORMAT),
        amount=credit.amount,
        rate=credit.rate,
        interest=credit.interest,
        total=credit.total,
        terms=_terms(credit),
        paid=paid,
        balance=balance(credit),
        status=_status(credit, schedule),
        payments=payments,
        schedule=schedule,
        next_payment=next_payment,
        highlighted_payment=highlighted,
    )
    return replace(ticket, text=render_text(ticket))


def render_text(ticket: CreditTicket) -> str:
    """El ticket como texto, con el formato de WhatsApp (*negritas*)."""
    lines = [f"*{ticket.business}*", f"*{ticket.title}* · Crédito {ticket.folio}", ""]
    if ticket.highlighted_payment:
        payment = ticket.highlighted_payment
        lines += [
            f"Abono #{payment.number}: *{_money(payment.amount)}* ({payment.payment_type})",
            f"Fecha: {payment.occurred_at}",
            "",
        ]
    lines += [
        f"Cliente: {ticket.customer}",
        f"Concepto: {ticket.concept}",
        f"Otorgado: {ticket.granted_at}",
        "",
        f"Importe: {_money(ticket.amount)}",
    ]
    if ticket.rate > ZERO:
        lines.append(f"Tasa fija: {ticket.rate.normalize():f} % = {_money(ticket.interest)}")
    else:
        lines.append("Sin tasa: no se cobra interés")
    lines += [
        f"*Total a pagar: {_money(ticket.total)}*",
        f"Plazo: {ticket.terms}",
        "",
    ]
    if ticket.payments:
        lines.append("Abonos:")
        lines += [
            f"  {line.number}. {line.occurred_at} · {line.payment_type} · {_money(line.amount)}"
            f" → saldo {_money(line.new_balance)}"
            for line in ticket.payments
        ]
        lines.append("")
    lines += [
        f"Total abonado: {_money(ticket.paid)}",
        f"*Saldo: {_money(ticket.balance)}*",
        f"Estado: {ticket.status}",
    ]
    if len(ticket.schedule) > 1:
        lines += ["", "Calendario:"]
        lines += [
            f"  {line.number}. {line.due_date.strftime(DATE_FORMAT)} · {_money(line.amount)}"
            f" · {line.status}"
            for line in ticket.schedule
        ]
    if ticket.next_payment:
        missing = ticket.next_payment.amount - ticket.next_payment.covered
        lines += [
            "",
            f"Próximo pago: {_money(missing)} a más tardar el "
            f"{ticket.next_payment.due_date.strftime(DATE_FORMAT)}",
        ]
    return "\n".join(lines)
