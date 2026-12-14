"""Serializadores del módulo `customers`."""

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.customers.models import Customer

PHONE_MIN_DIGITS = 10
PHONE_MAX_DIGITS = 15


class CustomerSerializer(BaseSerializer[Customer]):
    """Cliente. Su teléfono y su correo solo se ven aquí, con permiso y conexión."""

    phone = serializers.CharField(max_length=20, required=False, allow_null=True, allow_blank=True)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    credit_limit = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=0, required=False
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
            "credit_limit",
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
