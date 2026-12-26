"""Vistas del módulo `sales`."""

from dataclasses import asdict
from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from common.auth import principal_of
from common.permissions import VIEW
from common.viewsets import ResourceViewSet
from modules.sales import services
from modules.sales.models import PaymentMethod, Sale
from modules.sales.permissions import CANCEL, MODULE_KEY
from modules.sales.serializers import (
    CustomerConsumptionQuerySerializer,
    CustomerConsumptionSerializer,
    PaymentMethodSerializer,
    SaleCancelSerializer,
    SaleSerializer,
)


class PaymentMethodViewSet(ResourceViewSet[PaymentMethod]):
    queryset = PaymentMethod.all_objects.all()
    serializer_class = PaymentMethodSerializer
    service_class = services.PaymentMethodService
    permission_module = MODULE_KEY
    permission_resource = "metodo_pago"
    syncable = True
    filterset_fields = ("payment_type_id",)
    search_fields = ("name",)

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Un negocio ya nace con sus formas de pago. Esto cubre al que se registró antes
        # de eso y todavía no pasó por `prepare_payment_methods`.
        services.ensure_default_payment_methods()
        return super().list(request, *args, **kwargs)


class SaleViewSet(ResourceViewSet[Sale]):
    """Ventas. Se registran y se cancelan: no se editan ni se inactivan."""

    queryset = Sale.all_objects.prefetch_related(
        "lines__taxes", "payments__payment_method"
    ).order_by("-occurred_at", "-id")
    serializer_class = SaleSerializer
    service_class = services.SaleService
    permission_module = MODULE_KEY
    permission_resource = "venta"
    permission_actions = {"cancel": CANCEL, "customer_summary": VIEW}
    http_method_names = ("get", "post", "head", "options")
    supports_inactivation = False
    syncable = True
    filterset_fields = ("state_id", "branch_id", "device_id", "customer_id", "seller_id")
    search_fields = ("folio",)
    ordering_fields = ("occurred_at", "total")

    def perform_create(self, serializer: BaseSerializer[Sale]) -> None:
        services.ensure_can_set_credit_rate(principal_of(self.request), serializer.validated_data)
        super().perform_create(serializer)

    @extend_schema(request=SaleCancelSerializer, responses=SaleSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        body = SaleCancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        sale = services.SaleService().cancel(self.get_object(), body.validated_data["reason"])
        return Response(self.get_serializer(sale).data)

    @extend_schema(
        parameters=[OpenApiParameter("customer_id", str, required=True)],
        responses=CustomerConsumptionSerializer,
    )
    @action(detail=False, methods=["get"], url_path="customer-summary")
    def customer_summary(self, request: Request) -> Response:
        """Consumo del cliente: de contado, a crédito y lo que debe."""
        query = CustomerConsumptionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        consumption = services.customer_consumption(query.validated_data["customer_id"])
        return Response(CustomerConsumptionSerializer(asdict(consumption)).data)
