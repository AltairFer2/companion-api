"""Modelos del módulo `catalog`.

Categorías, impuestos, productos, sus impuestos y variantes.
"""

import uuid

from django.db import models

from common.models import TenantModel, primary_key

# cat_tipo_producto
PRODUCT_TYPE_SIMPLE = 1
PRODUCT_TYPE_WITH_VARIANTS = 2
PRODUCT_TYPE_SERVICE = 3
PRODUCT_TYPE_RECIPE = 4

# cat_unidad_medida
UNIT_PIECE = 1


class Category(TenantModel):
    """Categoría de productos. Puede tener subcategorías."""

    id = primary_key("categoria")
    parent = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        db_column="id_categoria_padre_fk",
        related_name="children",
        null=True,
        blank=True,
    )
    name = models.CharField(db_column="nombre", max_length=100)
    sort_order = models.IntegerField(db_column="orden", default=0)

    class Meta(TenantModel.Meta):
        db_table = "ope_categoria"
        ordering = ("sort_order", "name")


class Brand(TenantModel):
    """Marca de productos del negocio, como Scribe o Truper."""

    id = primary_key("marca")
    name = models.CharField(db_column="nombre", max_length=80)

    class Meta(TenantModel.Meta):
        db_table = "ope_marca"
        ordering = ("name",)


class Tax(TenantModel):
    """Impuesto del negocio, por ejemplo "IVA 16 %". La tasa va en porcentaje."""

    id = primary_key("impuesto")
    tax_type_id = models.SmallIntegerField(db_column="id_tipo_impuesto_fk")
    name = models.CharField(db_column="nombre", max_length=60)
    rate = models.DecimalField(db_column="tasa", max_digits=7, decimal_places=4)
    is_default = models.BooleanField(db_column="es_predeterminado", default=False)

    class Meta(TenantModel.Meta):
        db_table = "ope_impuesto"
        ordering = ("name",)


class Product(TenantModel):
    """Lo que el negocio ofrece. Lo que se vende y se cuenta es su variante."""

    id = primary_key("producto")
    category = models.ForeignKey(
        Category,
        on_delete=models.DO_NOTHING,
        db_column="id_categoria_fk",
        related_name="products",
        null=True,
        blank=True,
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.DO_NOTHING,
        db_column="id_marca_fk",
        related_name="products",
        null=True,
        blank=True,
    )
    product_type_id = models.SmallIntegerField(
        db_column="id_tipo_producto_fk", default=PRODUCT_TYPE_SIMPLE
    )
    unit_id = models.SmallIntegerField(db_column="id_unidad_medida_fk", default=UNIT_PIECE)
    name = models.CharField(db_column="nombre", max_length=150)
    description = models.TextField(db_column="descripcion", null=True, blank=True)
    tracks_inventory = models.BooleanField(db_column="controla_inventario", default=True)
    image_url = models.CharField(db_column="url_imagen", max_length=500, null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "ope_producto"
        ordering = ("name",)

    @property
    def is_service(self) -> bool:
        """Un servicio, como una copia o un trámite: no lleva inventario."""
        return self.product_type_id == PRODUCT_TYPE_SERVICE

    @property
    def tax_ids(self) -> list[uuid.UUID]:
        """Impuestos vigentes del producto."""
        return [link.tax_id for link in self.tax_links.all()]


class ProductTax(TenantModel):
    """Impuesto que grava un producto. Quitarlo inactiva la fila."""

    id = primary_key("producto_impuesto")
    product = models.ForeignKey(
        Product, on_delete=models.DO_NOTHING, db_column="id_producto_fk", related_name="tax_links"
    )
    tax = models.ForeignKey(
        Tax, on_delete=models.DO_NOTHING, db_column="id_impuesto_fk", related_name="+"
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_producto_impuesto"


class Variant(TenantModel):
    """Lo que se vende y se cuenta. Un producto simple tiene una sola, sin nombre."""

    id = primary_key("variante")
    product = models.ForeignKey(
        Product, on_delete=models.DO_NOTHING, db_column="id_producto_fk", related_name="variants"
    )
    name = models.CharField(db_column="nombre", max_length=100, null=True, blank=True)
    sku = models.CharField(max_length=40)
    price = models.DecimalField(db_column="precio", max_digits=14, decimal_places=2)
    cost = models.DecimalField(db_column="costo", max_digits=14, decimal_places=4, default=0)

    class Meta(TenantModel.Meta):
        db_table = "ope_variante"
        ordering = ("sku",)
