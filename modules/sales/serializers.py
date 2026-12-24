"""Serializadores del módulo `sales`."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.sales.models import PaymentMethod, Sale, SaleLine, SaleLineTax, SalePayment

MONEY_DIGITS = 14
MONEY_DECIMALS = 2
MAX_LINES = 500
MAX_PAYMENTS = 10
MIN_QUANTITY = Decimal("0.001")
MIN_PAYMENT = Decimal("0.01")
MAX_CREDIT_PAYMENTS = 60
MAX_CREDIT_RATE = 30


class PaymentMethodSerializer(BaseSerializer[PaymentMethod]):
    class Meta:
        model = PaymentMethod
        fields = (*COMMON_FIELDS, "name", "payment_type_id")


class SaleLineTaxSerializer(serializers.ModelSerializer[SaleLineTax]):
    class Meta:
        model = SaleLineTax
        fields = ("tax_id", "rate", "amount")
        read_only_fields = fields


class SaleLineSerializer(serializers.ModelSerializer[SaleLine]):
    """Al vender solo se envían la variante, la cantidad y el descuento.

    El precio, la descripción y los impuestos los pone el servidor con lo que
    dice el catálogo: nunca se confía en un precio enviado por el cliente. La
    excepción es `unit_price` en una venta cobrada sin conexión, que llega por
    `/sync/upload/`: ahí es el precio que el dispositivo ya cobró. En
    `POST /sales/` se ignora.
    """

    variant_id = serializers.UUIDField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=MIN_QUANTITY)
    unit_price = serializers.DecimalField(
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_DECIMALS,
        min_value=0,
        required=False,
        help_text=(
            "Precio unitario de la partida. Solo se toma del cliente en una venta "
            "cobrada sin conexión que llega por `/sync/upload/`."
        ),
    )
    discount = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, min_value=0, required=False
    )
    taxes = SaleLineTaxSerializer(many=True, read_only=True)

    class Meta:
        model = SaleLine
        fields = (
            "id",
            "variant_id",
            "description",
            "quantity",
            "unit_price",
            "discount",
            "tax",
            "total",
            "taxes",
        )
        read_only_fields = ("id", "description", "tax", "total")


class SalePaymentSerializer(serializers.ModelSerializer[SalePayment]):
    payment_method = serializers.PrimaryKeyRelatedField(queryset=PaymentMethod.objects)
    payment_method_name = serializers.CharField(source="payment_method.name", read_only=True)
    amount = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, min_value=MIN_PAYMENT
    )

    class Meta:
        model = SalePayment
        fields = ("id", "payment_method", "payment_method_name", "amount", "reference")
        read_only_fields = ("id",)


class SaleCreditTermsSerializer(serializers.Serializer[Any]):
    """Plazo de lo que se paga a crédito: pagos con su frecuencia, o una fecha límite.

    La tasa es opcional: sin ella se aplica la del cliente.
    """

    term_type_id = serializers.IntegerField()
    number_of_payments = serializers.IntegerField(
        min_value=1, max_value=MAX_CREDIT_PAYMENTS, required=False, allow_null=True
    )
    frequency_id = serializers.IntegerField(required=False, allow_null=True)
    deadline = serializers.DateField(required=False, allow_null=True)
    rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=MAX_CREDIT_RATE, required=False
    )


class SaleSerializer(BaseSerializer[Sale]):
    lines = SaleLineSerializer(many=True, allow_empty=False)
    payments = SalePaymentSerializer(many=True, allow_empty=False)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    occurred_at = serializers.DateTimeField(required=False)
    expected_total = serializers.DecimalField(
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_DECIMALS,
        min_value=0,
        required=False,
        write_only=True,
        help_text=(
            "Total que ya se cobró. Si el servidor calcula otro, la venta no se "
            "registra y responde `total_distinto` con los dos totales."
        ),
    )
    credit_terms = SaleCreditTermsSerializer(required=False, write_only=True)

    class Meta:
        model = Sale
        fields = (
            *COMMON_FIELDS,
            "folio",
            "state_id",
            "branch_id",
            "device_id",
            "seller_id",
            "customer_id",
            "subtotal",
            "discount_total",
            "tax_total",
            "total",
            "paid_total",
            "change",
            "occurred_at",
            "notes",
            "cancelled_at",
            "cancellation_reason",
            "lines",
            "payments",
            "expected_total",
            "credit_terms",
        )
        read_only_fields = (
            "folio",
            "state_id",
            "branch_id",
            "device_id",
            "seller_id",
            "subtotal",
            "discount_total",
            "tax_total",
            "total",
            "paid_total",
            "change",
            "cancelled_at",
            "cancellation_reason",
        )

    def validate_lines(self, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(lines) > MAX_LINES:
            raise serializers.ValidationError(f"Una venta admite hasta {MAX_LINES} partidas.")
        return lines

    def validate_payments(self, payments: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if len(payments) > MAX_PAYMENTS:
            raise serializers.ValidationError(f"Una venta admite hasta {MAX_PAYMENTS} pagos.")
        return payments


class SaleCancelSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=200)


class CustomerConsumptionQuerySerializer(serializers.Serializer[Any]):
    customer_id = serializers.UUIDField()


class CustomerConsumptionSerializer(serializers.Serializer[Any]):
    """Consumo del cliente en el negocio. Lo de crédito va sin el interés."""

    purchases = serializers.IntegerField(help_text="Ventas completadas.")
    last_purchase_at = serializers.DateTimeField(allow_null=True)
    cash = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, help_text="Pagado de contado."
    )
    credit = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, help_text="Llevado a crédito."
    )
    total = serializers.DecimalField(max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS)
    credit_interest = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    credit_paid = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, help_text="Abonado a sus créditos."
    )
    balance = serializers.DecimalField(
        max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS, help_text="Lo que debe hoy."
    )
