"""Serializadores del módulo `catalog`."""

from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.catalog.models import (
    PRODUCT_TYPE_SERVICE,
    PRODUCT_TYPE_SIMPLE,
    Brand,
    Category,
    Product,
    Tax,
    Variant,
)

MAX_RATE = 100


class CategorySerializer(BaseSerializer[Category]):
    class Meta:
        model = Category
        fields = (*COMMON_FIELDS, "name", "parent", "sort_order")


class BrandSerializer(BaseSerializer[Brand]):
    class Meta:
        model = Brand
        fields = (*COMMON_FIELDS, "name")


class TaxSerializer(BaseSerializer[Tax]):
    rate = serializers.DecimalField(max_digits=7, decimal_places=4, min_value=0, max_value=MAX_RATE)

    class Meta:
        model = Tax
        fields = (*COMMON_FIELDS, "name", "tax_type_id", "rate", "is_default")


class ProductVariantSerializer(serializers.ModelSerializer[Variant]):
    """Variante dentro de su producto. Con `id` se cambia; sin él, se crea."""

    id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=100, required=False, allow_null=True, allow_blank=True)
    # Sin SKU, el catálogo le asigna el siguiente consecutivo.
    sku = serializers.CharField(max_length=40, required=False, allow_blank=True, allow_null=True)
    price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    cost = serializers.DecimalField(max_digits=14, decimal_places=4, min_value=0, required=False)

    class Meta:
        model = Variant
        fields = ("id", "name", "sku", "price", "cost")


class ProductSerializer(BaseSerializer[Product]):
    tax_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    variants = ProductVariantSerializer(many=True, required=False)
    category_name = serializers.CharField(source="category.name", read_only=True, allow_null=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True, allow_null=True)
    is_service = serializers.BooleanField(
        required=False,
        help_text="Un servicio, como una copia o un trámite: no lleva inventario.",
    )

    class Meta:
        model = Product
        fields = (
            *COMMON_FIELDS,
            "name",
            "description",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "product_type_id",
            "is_service",
            "unit_id",
            "tracks_inventory",
            "image_url",
            "tax_ids",
            "variants",
        )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        is_service = attrs.pop("is_service", None)
        if is_service is not None:
            current = attrs.get(
                "product_type_id", getattr(self.instance, "product_type_id", PRODUCT_TYPE_SIMPLE)
            )
            if is_service:
                attrs["product_type_id"] = PRODUCT_TYPE_SERVICE
            elif current == PRODUCT_TYPE_SERVICE:
                # El catálogo decide si queda simple o con presentaciones.
                attrs["product_type_id"] = PRODUCT_TYPE_SIMPLE
        if self.instance is None and not attrs.get("variants"):
            raise serializers.ValidationError({"variants": "Indica el precio del producto."})
        return attrs


class VariantSerializer(BaseSerializer[Variant]):
    """Variante con los datos de su producto, para buscar qué vender."""

    product_id = serializers.UUIDField(read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_id = serializers.IntegerField(source="product.unit_id", read_only=True)
    tax_ids = serializers.ListField(
        source="product.tax_ids", child=serializers.UUIDField(), read_only=True
    )
    price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    cost = serializers.DecimalField(max_digits=14, decimal_places=4, min_value=0, required=False)

    class Meta:
        model = Variant
        fields = (
            *COMMON_FIELDS,
            "product_id",
            "product_name",
            "unit_id",
            "tax_ids",
            "name",
            "sku",
            "price",
            "cost",
        )


class ProductSuggestionQuerySerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150, allow_blank=True)
    category = serializers.UUIDField(required=False, allow_null=True)


class ProductSuggestionSerializer(serializers.Serializer[Any]):
    """Lo que se propone al capturar un producto. Nada se aplica solo."""

    category = serializers.UUIDField(
        source="category_id", allow_null=True, help_text="Categoría sugerida por el nombre."
    )
    brand = serializers.UUIDField(
        source="brand_id", allow_null=True, help_text="Marca que aparece en el nombre."
    )
    presentations = serializers.ListField(
        child=serializers.CharField(), help_text="Palabras para armar el nombre de la presentación."
    )
    is_service = serializers.BooleanField(
        help_text="Si el nombre suena a servicio, como «CURP» o «Copia»: no lleva inventario."
    )
