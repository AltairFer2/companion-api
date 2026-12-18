"""Serializadores del módulo `finance`."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.customers import services as customers
from modules.finance.models import (
    CREDIT_CANCELLED,
    MONEY_DECIMALS,
    MONEY_DIGITS,
    Credit,
    CreditPayment,
    ScheduledPayment,
)
from modules.finance.services import MAX_PAYMENTS, MAX_RATE, ZERO

MIN_AMOUNT = Decimal("0.01")


def _money(**options: Any) -> serializers.DecimalField:
    return serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, **options
    )


class ScheduledPaymentSerializer(serializers.ModelSerializer[ScheduledPayment]):
    class Meta:
        model = ScheduledPayment
        fields = ("number", "due_date", "amount")
        read_only_fields = fields


class CreditPaymentSerializer(serializers.ModelSerializer[CreditPayment]):
    class Meta:
        model = CreditPayment
        fields = (
            "id",
            "sequence",
            "payment_type_id",
            "amount",
            "previous_balance",
            "new_balance",
            "reference",
            "notes",
            "occurred_at",
        )
        read_only_fields = fields


class CreditSerializer(BaseSerializer[Credit]):
    """Crédito con su calendario, sus abonos y su saldo.

    Al otorgarlo directo se envían el cliente, el importe, el concepto, el plazo
    y, si se quiere otra que la del cliente, la tasa.
    """

    customer_id = serializers.UUIDField()
    customer_name = serializers.SerializerMethodField()
    amount = _money(min_value=MIN_AMOUNT)
    rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=MAX_RATE, required=False
    )
    number_of_payments = serializers.IntegerField(
        min_value=1, max_value=MAX_PAYMENTS, required=False, allow_null=True
    )
    frequency_id = serializers.IntegerField(required=False, allow_null=True)
    deadline = serializers.DateField(required=False, allow_null=True)
    paid = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()
    schedule = ScheduledPaymentSerializer(many=True, read_only=True)
    payments = CreditPaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Credit
        fields = (
            *COMMON_FIELDS,
            "folio",
            "state_id",
            "customer_id",
            "customer_name",
            "sale_id",
            "concept",
            "amount",
            "rate",
            "interest",
            "total",
            "term_type_id",
            "number_of_payments",
            "frequency_id",
            "deadline",
            "granted_at",
            "paid_at",
            "cancelled_at",
            "cancellation_reason",
            "paid",
            "balance",
            "schedule",
            "payments",
        )
        read_only_fields = (
            "folio",
            "state_id",
            "sale_id",
            "interest",
            "total",
            "granted_at",
            "paid_at",
            "cancelled_at",
            "cancellation_reason",
        )

    def _paid(self, credit: Credit) -> Decimal:
        return sum((payment.amount for payment in credit.payments.all()), ZERO)

    def get_customer_name(self, credit: Credit) -> str:
        """En una lista, los nombres de todos los clientes se piden de una vez."""
        names: dict[Any, str] = self.context.setdefault("customer_names", {})
        if credit.customer_id not in names:
            listed = getattr(self.parent, "instance", None) or [credit]
            names.update(customers.customer_names([item.customer_id for item in listed]))
        return names.get(credit.customer_id, "")

    def get_paid(self, credit: Credit) -> Decimal:
        return self._paid(credit)

    def get_balance(self, credit: Credit) -> Decimal:
        return ZERO if credit.state_id == CREDIT_CANCELLED else credit.total - self._paid(credit)


class CreditPaymentRequestSerializer(serializers.Serializer[Any]):
    amount = _money(min_value=MIN_AMOUNT)
    payment_type_id = serializers.IntegerField()
    reference = serializers.CharField(max_length=80, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=200, required=False, allow_blank=True)


class CreditCancelSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=200)


class CreditTicketSerializer(serializers.Serializer[Any]):
    """Ticket de un crédito o de uno de sus abonos.

    Además de estos campos trae su detalle (calendario, abonos, saldo) para
    quien quiera dibujarlo a su manera.
    """

    business = serializers.CharField()
    title = serializers.CharField()
    folio = serializers.CharField()
    text = serializers.CharField(
        help_text="El ticket listo para enviar, con el formato de WhatsApp."
    )


class CreditAccountSerializer(serializers.Serializer[Any]):
    """Cliente con el crédito activo: cuánto puede deber, a qué tasa y cuánto debe hoy.

    Límite 0: sin límite, y entonces `available` es nulo.
    """

    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    credit_limit = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, read_only=True
    )
    credit_rate = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    active_credits = serializers.IntegerField(read_only=True)
    balance = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, read_only=True
    )
    available = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, read_only=True, allow_null=True
    )
