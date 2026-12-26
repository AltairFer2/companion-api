"""API pública del módulo `sales`: formas de pago y la venta de mostrador.

Una venta se registra completa (partidas, impuestos y pagos) en una sola
transacción, con la foto de precios del catálogo. No se edita: se cancela.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Count, Max, Sum
from django.utils import timezone

from common import events, tenancy
from common.constants import ORIGIN_SYNC
from common.errors import DomainError, NotFoundError
from common.locks import lock_for_transaction
from common.services import BaseService
from modules.catalog import services as catalog
from modules.customers import services as customers
from modules.finance import services as finance
from modules.iam import services as iam
from modules.org import services as org
from modules.sales import totals
from modules.sales.models import (
    PAYMENT_TYPE_CARD,
    PAYMENT_TYPE_CASH,
    PAYMENT_TYPE_CREDIT,
    PAYMENT_TYPE_TRANSFER,
    SALE_CANCELLED,
    SALE_COMPLETED,
    PaymentMethod,
    Sale,
    SaleLine,
    SaleLineTax,
    SalePayment,
)

PRICES_INCLUDE_TAX = "precios_incluyen_impuesto"
FOLIO_DIGITS = 6
# Con las que nace un negocio. Después las administra desde la app.
DEFAULT_PAYMENT_METHODS = (
    ("Efectivo", PAYMENT_TYPE_CASH),
    ("Tarjeta", PAYMENT_TYPE_CARD),
    ("Transferencia", PAYMENT_TYPE_TRANSFER),
    ("Crédito", PAYMENT_TYPE_CREDIT),
)


# --- Errores --------------------------------------------------------------------


class DeviceRequiredError(DomainError):
    default_code = "dispositivo_requerido"
    default_detail = "Para vender, la sesión debe estar ligada a un dispositivo enrolado."


class BranchNotAllowedError(DomainError):
    status_code = 403
    default_code = "sucursal_no_permitida"
    default_detail = "No tienes acceso a la sucursal de este dispositivo."


class InvalidSaleError(DomainError):
    default_code = "venta_invalida"
    default_detail = "La venta no es válida."


class InsufficientPaymentError(DomainError):
    default_code = "pago_insuficiente"
    default_detail = "Los pagos no cubren el total de la venta."


class TotalMismatchError(DomainError):
    default_code = "total_distinto"
    default_detail = "El total de la venta ya no es el que se cobró. Revísala antes de registrarla."


class SaleAlreadyCancelledError(DomainError):
    status_code = 409
    default_code = "venta_ya_cancelada"
    default_detail = "La venta ya estaba cancelada."


# --- Formas de pago --------------------------------------------------------------


class PaymentMethodService(BaseService[PaymentMethod]):
    model = PaymentMethod


@transaction.atomic
def ensure_default_payment_methods() -> int:
    """Da de alta las formas de pago iniciales si el negocio no tiene ninguna.

    Las inactivas también cuentan: lo que el negocio inactivó no se repone ni
    se reactiva. Se puede repetir. Devuelve cuántas agregó.
    """
    if PaymentMethod.all_objects.exists():
        return 0
    for name, payment_type_id in DEFAULT_PAYMENT_METHODS:
        PaymentMethod.objects.create(name=name, payment_type_id=payment_type_id)
    return len(DEFAULT_PAYMENT_METHODS)


# --- Venta ----------------------------------------------------------------------


def _selling_point() -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Dispositivo, sucursal y vendedor de la sesión que registra la venta."""
    context = tenancy.current()
    if context.device_id is None or context.user_id is None:
        raise DeviceRequiredError()
    branch_id = iam.device_branch(context.device_id)
    if not iam.user_can_access_branch(context.user_id, branch_id):
        raise BranchNotAllowedError()
    return context.device_id, branch_id, context.user_id


def _next_folio(device_id: uuid.UUID) -> tuple[int, str]:
    """Serie del dispositivo más su consecutivo. Único por negocio.

    El candado dura lo que la transacción: dos ventas simultáneas del mismo
    dispositivo no pueden tomar el mismo consecutivo.
    """
    lock_for_transaction(str(device_id))
    last = (
        Sale.all_objects.filter(device_id=device_id)
        .order_by("-sequence")
        .values_list("sequence", flat=True)
        .first()
    )
    sequence = (last or 0) + 1
    return sequence, f"{iam.device_series(device_id)}-{sequence:0{FOLIO_DIGITS}d}"


def _line_discount(line: Mapping[str, Any], gross: Decimal, customer_discount: Decimal) -> Decimal:
    """El descuento enviado en la partida manda; si no trae, el del cliente VIP."""
    if line.get("discount") is not None:
        discount: Decimal = line["discount"]
        return discount
    return totals.to_cents(gross * customer_discount / totals.PERCENT)


def _priced_lines(
    lines: list[dict[str, Any]], customer_discount: Decimal = totals.ZERO
) -> list[tuple[dict[str, Any], catalog.SellableVariant, totals.LineTotals]]:
    """Cada partida con la foto de su variante y sus importes calculados.

    El precio es el del catálogo. Solo una venta que llega por sincronización
    conserva el que trae la partida: el dispositivo ya la cobró sin conexión.
    El costo y los impuestos salen siempre de aquí.
    """
    if not lines:
        raise InvalidSaleError("Una venta necesita al menos una partida.")
    variants = catalog.sellable_variants(line["variant_id"] for line in lines)
    prices_include_tax = org.property_bool(PRICES_INCLUDE_TAX)
    keeps_device_price = tenancy.current().origin == ORIGIN_SYNC
    priced = []
    for line in lines:
        variant = variants[line["variant_id"]]
        if keeps_device_price and line.get("unit_price") is not None:
            variant = replace(variant, price=line["unit_price"])
        quantity: Decimal = line["quantity"]
        if not variant.allows_decimals and quantity != quantity.to_integral_value():
            raise InvalidSaleError(f"{variant.description} se vende por pieza: sin decimales.")
        try:
            amounts = totals.line_totals(
                totals.LineInput(
                    quantity=quantity,
                    unit_price=variant.price,
                    discount=_line_discount(line, quantity * variant.price, customer_discount),
                    tax_rates=tuple(tax.rate for tax in variant.taxes),
                ),
                prices_include_tax=prices_include_tax,
            )
        except totals.DiscountTooLargeError as error:
            raise InvalidSaleError(
                f"El descuento de {variant.description} es mayor que su importe."
            ) from error
        priced.append((line, variant, amounts))
    return priced


def _ensure_expected_total(expected: Decimal | None, total: Decimal) -> None:
    """Si quien vende ya cobró un total y aquí resulta otro, la venta no se registra."""
    if expected is not None and expected != total:
        raise TotalMismatchError(data={"total": str(total), "expected_total": str(expected)})


def _payment_types(payments: list[dict[str, Any]]) -> dict[uuid.UUID, int]:
    """Tipo de cada forma de pago usada en la venta."""
    return dict(
        PaymentMethod.objects.filter(
            pk__in={payment["payment_method"].id for payment in payments}
        ).values_list("id", "payment_type_id")
    )


def _credit_amount(payments: list[dict[str, Any]]) -> Decimal:
    """Lo que se paga a crédito: abre un crédito al cliente."""
    types = _payment_types(payments)
    return sum(
        (
            payment["amount"]
            for payment in payments
            if types[payment["payment_method"].id] == PAYMENT_TYPE_CREDIT
        ),
        totals.ZERO,
    )


def _validated_payments(payments: list[dict[str, Any]], total: Decimal) -> tuple[Decimal, Decimal]:
    """Total pagado y cambio. Solo el efectivo puede dar cambio."""
    if not payments:
        raise InsufficientPaymentError()
    types = _payment_types(payments)
    paid = sum((payment["amount"] for payment in payments), totals.ZERO)
    if paid < total:
        raise InsufficientPaymentError()
    change = paid - total
    cash = sum(
        (
            payment["amount"]
            for payment in payments
            if types[payment["payment_method"].id] == PAYMENT_TYPE_CASH
        ),
        totals.ZERO,
    )
    if change > cash:
        raise InvalidSaleError("Solo se puede dar cambio de lo pagado en efectivo.")
    return paid, change


def ensure_can_set_credit_rate(principal: Any, data: Mapping[str, Any]) -> None:
    """Una venta a crédito lleva la tasa del cliente, salvo que la cambie quien puede."""
    rate = (data.get("credit_terms") or {}).get("rate")
    customer_id: uuid.UUID | None = data.get("customer_id")
    if rate is not None and customer_id is not None:
        customers.ensure_can_charge_rate(principal, customer_id, rate)


class SaleService(BaseService[Sale]):
    model = Sale

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Sale:
        """Registra una venta completa y deja pendiente el evento `venta.completada`."""
        device_id, branch_id, seller_id = _selling_point()
        customer_id: uuid.UUID | None = data.get("customer_id")
        customer_discount = totals.ZERO
        if customer_id is not None:
            customers.ensure_customer(customer_id)
            customer_discount = customers.vip_discount(customer_id)

        priced = _priced_lines(list(data["lines"]), customer_discount)
        sale_totals = totals.sale_totals([amounts for _, _, amounts in priced])
        # Antes que los pagos: si el total cambió, ese es el motivo que hay que decir.
        _ensure_expected_total(data.get("expected_total"), sale_totals.total)
        paid, change = _validated_payments(list(data["payments"]), sale_totals.total)
        on_credit = _credit_amount(list(data["payments"]))
        if on_credit > totals.ZERO and customer_id is None:
            raise InvalidSaleError("Para vender a crédito, indica el cliente.")
        if on_credit > totals.ZERO and not data.get("credit_terms"):
            raise InvalidSaleError("Para vender a crédito, indica el plazo de pago.")
        sequence, folio = _next_folio(device_id)

        sale = Sale(
            branch_id=branch_id,
            device_id=device_id,
            customer_id=customer_id,
            seller_id=seller_id,
            folio=folio,
            sequence=sequence,
            subtotal=sale_totals.subtotal,
            discount_total=sale_totals.discount,
            tax_total=sale_totals.tax,
            total=sale_totals.total,
            paid_total=paid,
            change=change,
            occurred_at=data.get("occurred_at") or timezone.now(),
            notes=data.get("notes"),
        )
        if data.get("id") is not None:
            sale.id = data["id"]
        sale.save(force_insert=True)

        for line, variant, amounts in priced:
            stored = SaleLine.objects.create(
                branch_id=branch_id,
                sale=sale,
                variant_id=variant.variant_id,
                description=variant.description,
                quantity=line["quantity"],
                unit_price=variant.price,
                discount=amounts.discount,
                tax=amounts.tax,
                total=amounts.total,
                unit_cost=variant.cost,
            )
            for tax, amount in zip(variant.taxes, amounts.taxes, strict=True):
                SaleLineTax.objects.create(
                    branch_id=branch_id,
                    line=stored,
                    tax_id=tax.tax_id,
                    rate=tax.rate,
                    amount=amount,
                )
        for payment in data["payments"]:
            SalePayment.objects.create(
                branch_id=branch_id,
                sale=sale,
                payment_method=payment["payment_method"],
                amount=payment["amount"],
                reference=payment.get("reference") or None,
            )

        if on_credit > totals.ZERO and customer_id is not None:
            terms = dict(data["credit_terms"])
            finance.grant_credit(
                customer_id=customer_id,
                amount=on_credit,
                concept=f"Venta {folio}",
                terms=finance.CreditTerms.from_data(terms),
                rate=terms.get("rate"),
                sale_id=sale.id,
                branch_id=branch_id,
                # El crédito nace cuando se cobró, aunque la venta suba después.
                granted_at=sale.occurred_at,
            )

        # El evento solo lleva identificadores, nunca datos de la venta ni del cliente.
        self.publish(events.SALE_COMPLETED, sale.id, {"id_venta": str(sale.id)})
        return sale

    @transaction.atomic
    def cancel(self, instance: Sale, reason: str) -> Sale:
        """Cancela la venta. No borra ni edita sus partidas."""
        sale: Sale = Sale.all_objects.select_for_update().get(pk=instance.pk)
        if sale.state_id == SALE_CANCELLED:
            raise SaleAlreadyCancelledError()
        finance.cancel_credits_of_sale(sale.id, reason)
        return self.update(
            sale,
            {
                "state_id": SALE_CANCELLED,
                "cancelled_at": timezone.now(),
                "cancellation_reason": reason,
            },
        )


# --- Ticket de la venta ---------------------------------------------------------------


@dataclass(frozen=True)
class TicketLine:
    description: str
    quantity: Decimal
    total: Decimal


@dataclass(frozen=True)
class SaleTicket:
    """Lo que otro módulo necesita saber de una venta para mandar su ticket."""

    sale_id: uuid.UUID
    branch_id: uuid.UUID
    customer_id: uuid.UUID | None
    folio: str
    occurred_at: datetime
    total: Decimal
    is_cancelled: bool
    lines: tuple[TicketLine, ...]


def sale_ticket(sale_id: uuid.UUID) -> SaleTicket:
    """Datos del ticket de una venta del negocio de la transacción."""
    sale: Sale | None = Sale.all_objects.filter(pk=sale_id).first()
    if sale is None:
        raise NotFoundError("La venta no existe.")
    return SaleTicket(
        sale_id=sale.id,
        branch_id=sale.branch_id,
        customer_id=sale.customer_id,
        folio=sale.folio,
        occurred_at=sale.occurred_at,
        total=sale.total,
        is_cancelled=sale.state_id == SALE_CANCELLED,
        lines=tuple(
            TicketLine(line.description, line.quantity, line.total) for line in sale.lines.all()
        ),
    )


# --- Consumo del cliente ------------------------------------------------------------


@dataclass(frozen=True)
class CustomerConsumption:
    """Lo que el cliente ha consumido en el negocio, de contado y a crédito.

    `credit` es lo que llevó a crédito sin el interés: desde una venta o un
    crédito directo. Las ventas y los créditos cancelados no cuentan.
    """

    purchases: int
    last_purchase_at: datetime | None
    cash: Decimal
    credit: Decimal
    total: Decimal
    credit_interest: Decimal
    credit_paid: Decimal
    balance: Decimal


def customer_consumption(customer_id: uuid.UUID) -> CustomerConsumption:
    customers.ensure_customer(customer_id)
    sales = Sale.all_objects.filter(customer_id=customer_id, state_id=SALE_COMPLETED)
    sold = sales.aggregate(count=Count("id"), total=Sum("total"), last=Max("occurred_at"))
    sold_on_credit = SalePayment.objects.filter(
        sale__in=sales, payment_method__payment_type_id=PAYMENT_TYPE_CREDIT
    ).aggregate(total=Sum("amount"))["total"]
    cash = (sold["total"] or totals.ZERO) - (sold_on_credit or totals.ZERO)
    credit = finance.customer_credit(customer_id)
    return CustomerConsumption(
        purchases=sold["count"],
        last_purchase_at=sold["last"],
        cash=cash,
        credit=credit.amount,
        total=cash + credit.amount,
        credit_interest=credit.interest,
        credit_paid=credit.paid,
        balance=credit.balance,
    )
