"""Vistas del módulo `finance`."""

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from common.errors import NotFoundError
from common.permissions import VIEW
from common.viewsets import ResourceViewSet
from modules.finance import services, tickets
from modules.finance.models import Credit, CreditPayment
from modules.finance.permissions import CANCEL, MODULE_KEY, PAY
from modules.finance.serializers import (
    CreditAccountSerializer,
    CreditCancelSerializer,
    CreditPaymentRequestSerializer,
    CreditPaymentSerializer,
    CreditSerializer,
    CreditTicketSerializer,
)

PAYMENT_PARAM = "payment"


class CreditViewSet(ResourceViewSet[Credit]):
    """Créditos a clientes. Se otorgan, se abonan y se cancelan: no se editan."""

    queryset = Credit.all_objects.prefetch_related("schedule", "payments")
    serializer_class = CreditSerializer
    service_class = services.CreditService
    permission_module = MODULE_KEY
    permission_resource = "credito"
    permission_actions = {"pay": PAY, "cancel": CANCEL, "ticket": VIEW}
    http_method_names = ("get", "post", "head", "options")
    supports_inactivation = False
    filterset_fields = ("customer_id", "state_id", "sale_id")
    search_fields = ("folio", "concept")
    ordering_fields = ("granted_at", "total", "deadline")

    @extend_schema(request=CreditPaymentRequestSerializer, responses=CreditPaymentSerializer)
    @action(detail=True, methods=["post"])
    def pay(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        body = CreditPaymentRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        payment = services.record_payment(self.get_object(), **body.validated_data)
        return Response(CreditPaymentSerializer(payment).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CreditCancelSerializer, responses=CreditSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        body = CreditCancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        credit = services.CreditService().cancel(self.get_object(), body.validated_data["reason"])
        return Response(self.get_serializer(credit).data)

    @extend_schema(
        parameters=[OpenApiParameter(PAYMENT_PARAM, OpenApiTypes.UUID, required=False)],
        responses=CreditTicketSerializer,
    )
    @action(detail=True, methods=["get"])
    def ticket(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Ticket del crédito; con `?payment=<abono>`, el de ese abono."""
        credit = self.get_object()
        payment_id = request.query_params.get(PAYMENT_PARAM)
        payment = None
        if payment_id:
            payment = CreditPayment.objects.filter(credit=credit, pk=payment_id).first()
            if payment is None:
                raise NotFoundError("Ese abono no es de este crédito.")
        ticket = tickets.build_ticket(credit, payment)
        return Response({**ticket.as_dict(), "text": tickets.render_text(ticket)})


class CreditAccountViewSet(viewsets.ReadOnlyModelViewSet[Any]):
    """Cartera de crédito: cada cliente con el crédito activo, deba o no."""

    serializer_class = CreditAccountSerializer
    permission_module = MODULE_KEY
    permission_resource = "credito"
    search_fields = ("name",)
    ordering_fields = ("name", "balance")

    def get_queryset(self) -> QuerySet[Any]:
        return services.credit_accounts()
