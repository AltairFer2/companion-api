"""Serializadores del módulo `messaging`."""

from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.messaging import rendering
from modules.messaging.models import TicketDelivery, TicketTemplate

_VARIABLES_HELP = "Variables: " + ", ".join(f"`{{{{{name}}}}}`" for name in rendering.VARIABLES)


def validate_variables(text: str) -> None:
    unknown = rendering.unknown_variables(text)
    if unknown:
        raise serializers.ValidationError(f"Variables que no existen: {', '.join(unknown)}.")


class TicketTemplateSerializer(BaseSerializer[TicketTemplate]):
    class Meta:
        model = TicketTemplate
        fields = (
            *COMMON_FIELDS,
            "name",
            "header",
            "body",
            "footer",
            "template_version",
            "is_default",
        )
        read_only_fields = ("template_version", "is_default")
        extra_kwargs = {
            "header": {"validators": [validate_variables]},
            "body": {"validators": [validate_variables], "help_text": _VARIABLES_HELP},
            "footer": {"validators": [validate_variables]},
        }


class TicketPreviewRequestSerializer(serializers.ModelSerializer[TicketTemplate]):
    """Los textos que se están editando. Lo que no se mande sale de la plantilla guardada."""

    class Meta:
        model = TicketTemplate
        fields = ("header", "body", "footer")
        extra_kwargs = TicketTemplateSerializer.Meta.extra_kwargs


class TicketPreviewSerializer(serializers.Serializer[Any]):
    text = serializers.CharField(help_text="El ticket de una venta de ejemplo.")


class TicketDeliverySerializer(BaseSerializer[TicketDelivery]):
    """Envío de un ticket. Nunca trae el teléfono ni el texto que se mandó."""

    class Meta:
        model = TicketDelivery
        fields = (
            *COMMON_FIELDS,
            "sale_id",
            "branch_id",
            "state_id",
            "omission_reason_id",
            "is_manual",
            "is_simulated",
            "attempts",
            "next_attempt_at",
            "sent_at",
            "template_version",
            "last_error",
        )
        read_only_fields = tuple(name for name in fields if name not in ("id", "sale_id"))
