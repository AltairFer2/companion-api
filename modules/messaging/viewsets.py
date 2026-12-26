"""Vistas del módulo `messaging`."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.request import Request
from rest_framework.response import Response

from common.permissions import VIEW
from common.viewsets import ResourceViewSet
from modules.messaging import services
from modules.messaging.models import TicketDelivery, TicketTemplate
from modules.messaging.permissions import MODULE_KEY, SEND_TICKET
from modules.messaging.serializers import (
    TicketDeliverySerializer,
    TicketPreviewRequestSerializer,
    TicketPreviewSerializer,
    TicketTemplateSerializer,
)


class TicketTemplateViewSet(ResourceViewSet[TicketTemplate]):
    """La plantilla del ticket del negocio. Se edita; no se agrega ni se inactiva."""

    queryset = TicketTemplate.all_objects.all()
    serializer_class = TicketTemplateSerializer
    service_class = services.TicketTemplateService
    permission_module = MODULE_KEY
    permission_resource = "plantilla"
    http_method_names = ("get", "patch", "head", "options")
    supports_inactivation = False

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Un negocio ya nace con su plantilla. Esto cubre al que se registró antes de eso.
        services.default_template()
        return super().list(request, *args, **kwargs)


class TicketPreviewViewSet(viewsets.ViewSet):
    """Vista previa del ticket. No es un registro: no guarda nada."""

    permission_module = MODULE_KEY
    permission_resource = "plantilla"
    permission_actions = {"create": VIEW}

    @extend_schema(request=TicketPreviewRequestSerializer, responses={200: TicketPreviewSerializer})
    def create(self, request: Request) -> Response:
        """Cómo quedaría el ticket con los textos enviados. Lo que no se mande sale
        de la plantilla guardada."""
        draft = TicketPreviewRequestSerializer(data=request.data, partial=True)
        draft.is_valid(raise_exception=True)
        return Response({"text": services.preview(draft.validated_data)})


class TicketDeliveryViewSet(ResourceViewSet[TicketDelivery]):
    """Envíos de tickets. Crear uno es reenviar a mano el ticket de una venta."""

    queryset = TicketDelivery.all_objects.order_by("-created_at", "-id")
    serializer_class = TicketDeliverySerializer
    service_class = services.TicketDeliveryService
    permission_module = MODULE_KEY
    permission_resource = "envio"
    permission_actions = {"create": SEND_TICKET}
    http_method_names = ("get", "post", "head", "options")
    supports_inactivation = False
    filterset_fields = ("sale_id", "branch_id", "state_id", "is_manual")
    ordering_fields = ("created_at", "sent_at")
