"""API pública del módulo `sales`: formas de pago y la venta de mostrador.

Una venta se registra completa (partidas, impuestos y pagos) en una sola
transacción, con la foto de precios del catálogo. No se edita: se cancela.
"""

import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.utils import timezone

from common import events, tenancy
from common.errors import DomainError
from common.services import BaseService
from modules.catalog import services as catalog
from modules.customers import services as customers
from modules.iam import services as iam
from modules.org import services as org
from modules.sales import totals
from modules.sales.models import (
    PAYMENT_TYPE_CARD,
    PAYMENT_TYPE_CASH,
    PAYMENT_TYPE_TRANSFER,
    SALE_CANCELLED,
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


class SaleAlreadyCancelledError(DomainError):
    status_code = 409
    default_code = "venta_ya_cancelada"
    default_detail = "La venta ya estaba cancelada."


# --- Formas de pago --------------------------------------------------------------


class PaymentMethodService(BaseService[PaymentMethod]):
    model = PaymentMethod


@transaction.atomic
def ensure_default_payment_methods() -> None:
    """Da de alta las formas de pago iniciales si el negocio no tiene ninguna."""
    if PaymentMethod.all_objects.exists():
        return
    for name, payment_type_id in DEFAULT_PAYMENT_METHODS:
        PaymentMethod.objects.create(name=name, payment_type_id=payment_type_id)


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
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [str(device_id)])
    last = (
        Sale.all_objects.filter(device_id=device_id)
        .order_by("-sequence")
        .values_list("sequence", flat=True)
        .first()
    )
    sequence = (last or 0) + 1
    return sequence, f"{iam.device_series(device_id)}-{sequence:0{FOLIO_DIGITS}d}"


def _priced_lines(
    lines: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], catalog.SellableVariant, totals.LineTotals]]:
    """Cada partida con la foto de su variante y sus importes calculados."""
    if not lines:
        raise InvalidSaleError("Una venta necesita al menos una partida.")
    variants = catalog.sellable_variants(line["variant_id"] for line in lines)
    prices_include_tax = org.property_bool(PRICES_INCLUDE_TAX)
    priced = []
    for line in lines:
        variant = variants[line["variant_id"]]
        quantity: Decimal = line["quantity"]
        if not variant.allows_decimals and quantity != quantity.to_integral_value():
            raise InvalidSaleError(f"{variant.description} se vende por pieza: sin decimales.")
        try:
            amounts = totals.line_totals(
                totals.LineInput(
                    quantity=quantity,
                    unit_price=variant.price,
                    discount=line.get("discount", totals.ZERO),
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


def _validated_payments(payments: list[dict[str, Any]], total: Decimal) -> tuple[Decimal, Decimal]:
    """Total pagado y cambio. Solo el efectivo puede dar cambio."""
    if not payments:
        raise InsufficientPaymentError()
    methods = {
        method.id: method
        for method in PaymentMethod.objects.filter(
            pk__in={payment["payment_method"].id for payment in payments}
        )
    }
    paid = sum((payment["amount"] for payment in payments), totals.ZERO)
    if paid < total:
        raise InsufficientPaymentError()
    change = paid - total
    cash = sum(
        (
            payment["amount"]
            for payment in payments
            if methods[payment["payment_method"].id].payment_type_id == PAYMENT_TYPE_CASH
        ),
        totals.ZERO,
    )
    if change > cash:
        raise InvalidSaleError("Solo se puede dar cambio de lo pagado en efectivo.")
    return paid, change


class SaleService(BaseService[Sale]):
    model = Sale

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Sale:
        """Registra una venta completa y deja pendiente el evento `venta.completada`."""
        device_id, branch_id, seller_id = _selling_point()
        customer_id: uuid.UUID | None = data.get("customer_id")
        if customer_id is not None:
            customers.ensure_customer(customer_id)

        priced = _priced_lines(list(data["lines"]))
        sale_totals = totals.sale_totals([amounts for _, _, amounts in priced])
        paid, change = _validated_payments(list(data["payments"]), sale_totals.total)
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

        # El evento solo lleva identificadores, nunca datos de la venta ni del cliente.
        self.publish(events.SALE_COMPLETED, sale.id, {"id_venta": str(sale.id)})
        return sale

    @transaction.atomic
    def cancel(self, instance: Sale, reason: str) -> Sale:
        """Cancela la venta. No borra ni edita sus partidas."""
        sale: Sale = Sale.all_objects.select_for_update().get(pk=instance.pk)
        if sale.state_id == SALE_CANCELLED:
            raise SaleAlreadyCancelledError()
        return self.update(
            sale,
            {
                "state_id": SALE_CANCELLED,
                "cancelled_at": timezone.now(),
                "cancellation_reason": reason,
            },
        )
