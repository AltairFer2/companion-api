"""Vistas del módulo `customers`."""

from django.db.models import QuerySet

from common.viewsets import ResourceViewSet
from modules.customers import services
from modules.customers.models import Customer
from modules.customers.permissions import MODULE_KEY
from modules.customers.serializers import CustomerSerializer

PHONE_PARAM = "phone"


class CustomerViewSet(ResourceViewSet[Customer]):
    """Clientes. Se buscan por nombre (`search`) o por teléfono exacto (`phone`)."""

    queryset = Customer.all_objects.all()
    serializer_class = CustomerSerializer
    service_class = services.CustomerService
    permission_module = MODULE_KEY
    permission_resource = "cliente"
    filterset_fields = ("accepts_whatsapp",)
    search_fields = ("name",)
    ordering_fields = ("name", "created_at")

    def get_queryset(self) -> QuerySet[Customer]:
        queryset = super().get_queryset()
        phone = self.request.query_params.get(PHONE_PARAM)
        return services.with_phone(queryset, phone) if phone else queryset
