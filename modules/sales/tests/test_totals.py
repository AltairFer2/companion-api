"""Aritmética de la venta: importes, impuestos y redondeo a centavos."""

from decimal import Decimal

import pytest

from modules.sales import totals
from modules.sales.totals import LineInput, line_totals

VAT = Decimal(16)
IEPS = Decimal(8)


def _line(
    quantity: str, price: str, *rates: Decimal, discount: str = "0", included: bool = True
) -> totals.LineTotals:
    return line_totals(
        LineInput(Decimal(quantity), Decimal(price), Decimal(discount), rates),
        prices_include_tax=included,
    )


def test_a_line_without_taxes_charges_exactly_its_amount() -> None:
    line = _line("3", "10.50")

    assert (line.base, line.tax, line.total) == (
        Decimal("31.50"),
        Decimal("0.00"),
        Decimal("31.50"),
    )


def test_tax_is_extracted_when_prices_include_it() -> None:
    line = _line("1", "116.00", VAT)

    assert (line.base, line.tax, line.total) == (
        Decimal("100.00"),
        Decimal("16.00"),
        Decimal("116.00"),
    )


def test_tax_is_added_when_prices_do_not_include_it() -> None:
    line = _line("1", "100.00", VAT, included=False)

    assert (line.base, line.tax, line.total) == (
        Decimal("100.00"),
        Decimal("16.00"),
        Decimal("116.00"),
    )


def test_the_discount_is_applied_before_the_tax() -> None:
    line = _line("2", "58.00", VAT, discount="16.00")

    assert line.discount == Decimal("16.00")
    assert (line.base, line.tax, line.total) == (
        Decimal("86.21"),
        Decimal("13.79"),
        Decimal("100.00"),
    )


@pytest.mark.parametrize("included", [True, False])
@pytest.mark.parametrize(
    ("quantity", "price"), [("1", "9.99"), ("0.335", "187.90"), ("7", "3.33"), ("1", "0.01")]
)
def test_base_plus_taxes_is_always_the_total(quantity: str, price: str, included: bool) -> None:
    line = _line(quantity, price, VAT, IEPS, included=included)

    assert line.base + sum(line.taxes) == line.total
    assert len(line.taxes) == 2
    assert all(amount == amount.quantize(Decimal("0.01")) for amount in (*line.taxes, line.base))


def test_rounding_is_half_up() -> None:
    assert totals.to_cents(Decimal("0.125")) == Decimal("0.13")
    assert totals.to_cents(Decimal("0.124")) == Decimal("0.12")
    assert _line("0.5", "0.25").total == Decimal("0.13")


def test_a_discount_larger_than_the_line_is_rejected() -> None:
    with pytest.raises(totals.DiscountTooLargeError):
        _line("1", "10.00", discount="10.01")


def test_sale_totals_add_up_the_lines() -> None:
    lines = [_line("1", "116.00", VAT), _line("2", "50.00", discount="10.00")]

    summary = totals.sale_totals(lines)

    assert summary == totals.SaleTotals(
        subtotal=Decimal("190.00"),
        discount=Decimal("10.00"),
        tax=Decimal("16.00"),
        total=Decimal("206.00"),
    )
    assert summary.subtotal + summary.tax == summary.total
