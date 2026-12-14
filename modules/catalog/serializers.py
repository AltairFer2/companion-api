"""Serializadores del módulo `catalog`."""

from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.catalog.models import Category, Product, Tax, Variant

MAX_RATE = 100


class CategorySerializer(BaseSerializer[Category]):
    class Meta:
        model = Category
        fields = (*COMMON_FIELDS, "name", "parent", "sort_order")


class TaxSerializer(BaseSerializer[Tax]):
    rate = serializers.DecimalField(max_digits=7, decimal_places=4, min_value=0, max_value=MAX_RATE)

    class Meta:
        model = Tax
        fields = (*COMMON_FIELDS, "name", "tax_type_id", "rate", "is_default")


class ProductVariantSerializer(serializers.ModelSerializer[Variant]):
    """Variante dentro de su producto. Con `id` se cambia; sin él, se crea."""

    id = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=100, required=False, allow_null=True, allow_blank=True)
    price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    cost = serializers.DecimalField(max_digits=14, decimal_places=4, min_value=0, required=False)

    class Meta:
        model = Variant
        fields = ("id", "name", "sku", "price", "cost")


class ProductSerializer(BaseSerializer[Product]):
    tax_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    variants = ProductVariantSerializer(many=True, required=False)
    category_name = serializers.CharField(source="category.name", read_only=True, allow_null=True)

    class Meta:
        model = Product
        fields = (
            *COMMON_FIELDS,
            "name",
            "description",
            "category",
            "category_name",
            "product_type_id",
            "unit_id",
            "tracks_inventory",
            "image_url",
            "tax_ids",
            "variants",
        )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        if self.instance is None and not attrs.get("variants"):
            raise serializers.ValidationError(
                {"variants": "Indica el SKU y el precio del producto."}
            )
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
