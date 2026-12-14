"""Vistas del módulo `sales`."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from common.viewsets import ResourceViewSet
from modules.sales import services
from modules.sales.models import PaymentMethod, Sale
from modules.sales.permissions import CANCEL, MODULE_KEY
from modules.sales.serializers import (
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
    filterset_fields = ("payment_type_id",)
    search_fields = ("name",)

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Un negocio nuevo recibe sus formas de pago iniciales la primera vez que las consulta.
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
    permission_actions = {"cancel": CANCEL}
    http_method_names = ("get", "post", "head", "options")
    supports_inactivation = False
    filterset_fields = ("state_id", "branch_id", "device_id", "customer_id", "seller_id")
    search_fields = ("folio",)
    ordering_fields = ("occurred_at", "total")

    @extend_schema(request=SaleCancelSerializer, responses=SaleSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        body = SaleCancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        sale = services.SaleService().cancel(self.get_object(), body.validated_data["reason"])
        return Response(self.get_serializer(sale).data)
