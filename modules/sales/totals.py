"""Cálculo de una venta: importes de cada partida, impuestos y totales.

Es aritmética pura, sin base de datos, para poder probarla con ejemplos. Todo
se calcula con `Decimal` y se redondea a centavos, mitad hacia arriba.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
PERCENT = Decimal(100)
ZERO = Decimal("0.00")


def to_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineInput:
    quantity: Decimal
    unit_price: Decimal
    discount: Decimal
    tax_rates: tuple[Decimal, ...]


@dataclass(frozen=True)
class LineTotals:
    """`base` es el importe sin impuestos y ya con el descuento; `total`, lo que se cobra."""

    discount: Decimal
    base: Decimal
    taxes: tuple[Decimal, ...]
    total: Decimal

    @property
    def tax(self) -> Decimal:
        return sum(self.taxes, ZERO)


class DiscountTooLargeError(ValueError):
    """El descuento es mayor que el importe de la partida."""


def line_totals(line: LineInput, *, prices_include_tax: bool) -> LineTotals:
    """Importes de una partida.

    Si los precios ya incluyen impuesto, el impuesto se extrae del importe; si
    no, se suma encima. Los centavos que sobran al repartir se cargan al
    último impuesto, para que base más impuestos dé exactamente el total.
    """
    gross = to_cents(line.quantity * line.unit_price)
    discount = to_cents(line.discount)
    if discount > gross:
        raise DiscountTooLargeError
    charged = gross - discount
    rate_sum = sum(line.tax_rates, Decimal(0))

    if not line.tax_rates:
        return LineTotals(discount, charged, (), charged)

    if prices_include_tax:
        base = to_cents(charged * PERCENT / (PERCENT + rate_sum))
        tax_total = charged - base
        total = charged
    else:
        base = charged
        tax_total = to_cents(base * rate_sum / PERCENT)
        total = base + tax_total

    taxes = [to_cents(base * rate / PERCENT) for rate in line.tax_rates[:-1]]
    taxes.append(tax_total - sum(taxes, ZERO))
    return LineTotals(discount, base, tuple(taxes), total)


@dataclass(frozen=True)
class SaleTotals:
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal


def sale_totals(lines: list[LineTotals]) -> SaleTotals:
    return SaleTotals(
        subtotal=sum((line.base for line in lines), ZERO),
        discount=sum((line.discount for line in lines), ZERO),
        tax=sum((line.tax for line in lines), ZERO),
        total=sum((line.total for line in lines), ZERO),
    )
