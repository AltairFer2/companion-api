"""Único archivo de rutas del proyecto.

Ningún módulo tiene su propio `urls.py`: toda ruta se declara aquí, en una
lista que se lee de arriba abajo.
"""

from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.routers import DefaultRouter
from rest_framework.viewsets import ViewSetMixin

from common.viewsets import CatalogViewSet
from modules.audit import viewsets as audit
from modules.catalog import viewsets as catalog
from modules.customers import viewsets as customers
from modules.finance import viewsets as finance
from modules.iam import viewsets as iam
from modules.messaging import viewsets as messaging
from modules.org import images as org_images
from modules.org import viewsets as org
from modules.sales import viewsets as sales
from modules.sync import viewsets as sync

# (prefijo de la ruta, viewset, nombre base)
VIEWSETS: tuple[tuple[str, type[ViewSetMixin], str], ...] = (
    # Acceso
    ("auth", iam.AuthViewSet, "auth"),
    ("members", iam.MemberViewSet, "member"),
    ("invitations", iam.InvitationViewSet, "invitation"),
    ("roles", iam.RoleViewSet, "role"),
    ("permissions", iam.PermissionViewSet, "permission"),
    ("devices", iam.DeviceViewSet, "device"),
    ("pins", iam.PinViewSet, "pin"),
    # Organización
    ("businesses", org.BusinessViewSet, "business"),
    ("branches", org.BranchViewSet, "branch"),
    ("properties", org.PropertyViewSet, "property"),
    ("files", org.FileViewSet, "file"),
    ("catalogs", CatalogViewSet, "catalog"),
    ("audit-log", audit.AuditLogViewSet, "audit-log"),
    # Catálogo
    ("categories", catalog.CategoryViewSet, "category"),
    ("brands", catalog.BrandViewSet, "brand"),
    ("taxes", catalog.TaxViewSet, "tax"),
    ("products", catalog.ProductViewSet, "product"),
    ("variants", catalog.VariantViewSet, "variant"),
    # Clientes y ventas
    ("customers", customers.CustomerViewSet, "customer"),
    ("payment-methods", sales.PaymentMethodViewSet, "payment-method"),
    ("sales", sales.SaleViewSet, "sale"),
    # Finanzas
    ("credit-accounts", finance.CreditAccountViewSet, "credit-account"),
    ("credits", finance.CreditViewSet, "credit"),
    # Tickets por WhatsApp
    ("ticket-templates", messaging.TicketTemplateViewSet, "ticket-template"),
    ("ticket-previews", messaging.TicketPreviewViewSet, "ticket-preview"),
    ("ticket-deliveries", messaging.TicketDeliveryViewSet, "ticket-delivery"),
    # Sincronización sin conexión
    ("sync", sync.SyncViewSet, "sync"),
)

router = DefaultRouter()
for prefix, viewset, basename in VIEWSETS:
    router.register(prefix, viewset, basename=basename)

urlpatterns = [
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    # Las imágenes que suben los negocios. No pasa por el router: no es un recurso.
    re_path(org_images.MEDIA_ROUTE, org.serve_media, name="media"),
    path("api/v1/", include(router.urls)),
]
