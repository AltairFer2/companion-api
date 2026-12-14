"""Vistas del módulo `catalog`. Solo declaran: la conducta vive en `ResourceViewSet`
y las reglas en los servicios."""

from common.constants import STATUS_ACTIVE
from common.viewsets import ResourceViewSet
from modules.catalog import serializers, services
from modules.catalog.models import Category, Product, Tax, Variant
from modules.catalog.permissions import MODULE_KEY


class CategoryViewSet(ResourceViewSet[Category]):
    queryset = Category.all_objects.all()
    serializer_class = serializers.CategorySerializer
    service_class = services.CategoryService
    permission_module = MODULE_KEY
    permission_resource = "categoria"
    filterset_fields = ("parent",)
    search_fields = ("name",)
    ordering_fields = ("name", "sort_order")


class TaxViewSet(ResourceViewSet[Tax]):
    queryset = Tax.all_objects.all()
    serializer_class = serializers.TaxSerializer
    service_class = services.TaxService
    permission_module = MODULE_KEY
    permission_resource = "impuesto"
    filterset_fields = ("tax_type_id", "is_default")
    search_fields = ("name",)
    ordering_fields = ("name", "rate")


class ProductViewSet(ResourceViewSet[Product]):
    queryset = Product.all_objects.select_related("category").prefetch_related(
        "variants", "tax_links"
    )
    serializer_class = serializers.ProductSerializer
    service_class = services.ProductService
    permission_module = MODULE_KEY
    permission_resource = "producto"
    filterset_fields = ("category", "product_type_id", "tracks_inventory")
    search_fields = ("name", "variants__sku")
    ordering_fields = ("name", "created_at")


class VariantViewSet(ResourceViewSet[Variant]):
    """Lo que se puede vender. Las variantes se crean y se quitan desde su producto."""

    queryset = (
        Variant.all_objects.filter(product__status_id=STATUS_ACTIVE)
        .select_related("product")
        .prefetch_related("product__tax_links")
    )
    serializer_class = serializers.VariantSerializer
    service_class = services.VariantService
    permission_module = MODULE_KEY
    permission_resource = "producto"
    http_method_names = ("get", "put", "patch", "head", "options")
    filterset_fields = ("product", "sku")
    search_fields = ("sku", "name", "product__name")
    ordering_fields = ("sku", "price")
