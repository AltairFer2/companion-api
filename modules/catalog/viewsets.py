"""Vistas del módulo `catalog`. Solo declaran: la conducta vive en `ResourceViewSet`
y las reglas en los servicios."""

from dataclasses import asdict
from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from common.constants import STATUS_ACTIVE
from common.permissions import VIEW
from common.viewsets import ResourceViewSet
from modules.catalog import serializers, services
from modules.catalog.models import Brand, Category, Product, Tax, Variant
from modules.catalog.permissions import MODULE_KEY


class CategoryViewSet(ResourceViewSet[Category]):
    queryset = Category.all_objects.all()
    serializer_class = serializers.CategorySerializer
    service_class = services.CategoryService
    permission_module = MODULE_KEY
    permission_resource = "categoria"
    syncable = True
    filterset_fields = ("parent",)
    search_fields = ("name",)
    ordering_fields = ("name", "sort_order")


class BrandViewSet(ResourceViewSet[Brand]):
    queryset = Brand.all_objects.all()
    serializer_class = serializers.BrandSerializer
    service_class = services.BrandService
    permission_module = MODULE_KEY
    permission_resource = "marca"
    syncable = True
    search_fields = ("name",)
    ordering_fields = ("name",)


class TaxViewSet(ResourceViewSet[Tax]):
    queryset = Tax.all_objects.all()
    serializer_class = serializers.TaxSerializer
    service_class = services.TaxService
    permission_module = MODULE_KEY
    permission_resource = "impuesto"
    syncable = True
    filterset_fields = ("tax_type_id", "is_default")
    search_fields = ("name",)
    ordering_fields = ("name", "rate")


class ProductViewSet(ResourceViewSet[Product]):
    queryset = Product.all_objects.select_related("category", "brand").prefetch_related(
        "variants", "tax_links"
    )
    serializer_class = serializers.ProductSerializer
    service_class = services.ProductService
    permission_module = MODULE_KEY
    permission_resource = "producto"
    filterset_fields = ("category", "brand", "product_type_id", "tracks_inventory")
    search_fields = ("name", "brand__name", "variants__sku")
    ordering_fields = ("name", "created_at")
    permission_actions = {"suggest": VIEW}
    importer = services.PRODUCT_IMPORTER
    syncable = True

    @extend_schema(
        parameters=[
            OpenApiParameter("name", str, required=True),
            OpenApiParameter("category", str, required=False),
        ],
        responses=serializers.ProductSuggestionSerializer,
    )
    @action(detail=False, methods=["get"])
    def suggest(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Categoría, marca y presentaciones que encajan con el nombre que se captura."""
        query = serializers.ProductSuggestionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        suggestion = services.suggest_for_product(
            query.validated_data["name"], query.validated_data.get("category")
        )
        return Response(serializers.ProductSuggestionSerializer(asdict(suggestion)).data)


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
    syncable = True
    filterset_fields = ("product", "sku")
    search_fields = ("sku", "name", "product__name")
    ordering_fields = ("sku", "price")
