"""Vistas del m贸dulo `customers`."""

from django.db.models import QuerySet
from rest_framework.serializers import BaseSerializer

from common.viewsets import ResourceViewSet
from modules.customers import services
from modules.customers.models import Customer
from modules.customers.permissions import MODULE_KEY
from modules.customers.serializers import CustomerSerializer

PHONE_PARAM = "phone"


class CustomerViewSet(ResourceViewSet[Customer]):
    """Clientes. Se buscan por nombre (`search`) o por tel茅fono exacto (`phone`)."""

    # El contacto viene junto: el teléfono y el correo salen en cada cliente.
    queryset = Customer.all_objects.select_related("contact")
    serializer_class = CustomerSerializer
    service_class = services.CustomerService
    permission_module = MODULE_KEY
    permission_resource = "cliente"
    filterset_fields = ("accepts_whatsapp", "credit_enabled")
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")
    importer = services.CUSTOMER_IMPORTER
    syncable = True

    def get_queryset(self) -> QuerySet[Customer]:
        queryset = super().get_queryset()
        phone = self.request.query_params.get(PHONE_PARAM)
        return services.with_phone(queryset, phone) if phone else queryset

    def perform_create(self, serializer: BaseSerializer[Customer]) -> None:
        services.ensure_can_configure_credit(self.request.user, serializer.validated_data, None)
        super().perform_create(serializer)

    def perform_update(self, serializer: BaseSerializer[Customer]) -> None:
        services.ensure_can_configure_credit(
            self.request.user, serializer.validated_data, serializer.instance
        )
        super().perform_update(serializer)
