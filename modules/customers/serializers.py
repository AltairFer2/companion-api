"""Serializadores del módulo `customers`."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.customers.models import Customer

PHONE_MIN_DIGITS = 10
PHONE_MAX_DIGITS = 15
MIN_CREDIT_RATE = Decimal(2)
MAX_CREDIT_RATE = Decimal(30)
MIN_DISCOUNT = Decimal(5)
MAX_DISCOUNT = Decimal(50)


class CustomerSerializer(BaseSerializer[Customer]):
    """Cliente. Su teléfono y su correo solo se ven aquí, con permiso y conexión."""

    phone = serializers.CharField(max_length=20, required=False, allow_null=True, allow_blank=True)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    credit_limit = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False
    )
    credit_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal(0),
        max_value=MAX_CREDIT_RATE,
        required=False,
        help_text="Tasa fija sobre el total de sus créditos: 0, o de 2 % a 30 %.",
    )
    discount_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal(0),
        max_value=MAX_DISCOUNT,
        required=False,
        help_text="Descuento del cliente VIP: 0, o de 5 % a 50 %.",
    )

    class Meta:
        model = Customer
        fields = (
            *COMMON_FIELDS,
            "name",
            "phone",
            "email",
            "accepts_whatsapp",
            "accepted_whatsapp_at",
            "credit_enabled",
            "credit_limit",
            "credit_rate",
            "is_vip",
            "discount_rate",
            "notes",
        )
        read_only_fields = ("accepted_whatsapp_at",)

    def validate_phone(self, value: str | None) -> str | None:
        if not value:
            return None
        digits = sum(character.isdigit() for character in value)
        if not PHONE_MIN_DIGITS <= digits <= PHONE_MAX_DIGITS:
            raise serializers.ValidationError(
                f"El teléfono debe tener de {PHONE_MIN_DIGITS} a {PHONE_MAX_DIGITS} dígitos."
            )
        return value

    def validate_credit_rate(self, value: Decimal) -> Decimal:
        if value and not MIN_CREDIT_RATE <= value <= MAX_CREDIT_RATE:
            raise serializers.ValidationError(
                f"La tasa va de {MIN_CREDIT_RATE} % a {MAX_CREDIT_RATE} %, o 0 si no lleva."
            )
        return value

    def validate_discount_rate(self, value: Decimal) -> Decimal:
        if value and not MIN_DISCOUNT <= value <= MAX_DISCOUNT:
            raise serializers.ValidationError(
                f"El descuento va de {MIN_DISCOUNT} % a {MAX_DISCOUNT} %, o 0 si no lleva."
            )
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Sin VIP no hay descuento: al quitarlo, el descuento vuelve a 0."""
        attrs = super().validate(attrs)
        is_vip = attrs.get("is_vip", getattr(self.instance, "is_vip", False))
        if not is_vip:
            if attrs.get("discount_rate"):
                raise serializers.ValidationError(
                    {"discount_rate": "Solo un cliente VIP lleva descuento."}
                )
            if "is_vip" in attrs:
                attrs["discount_rate"] = Decimal(0)
        return attrs
