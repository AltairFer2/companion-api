"""Modelos del módulo `sales`.

Formas de pago y la venta de mostrador con sus partidas, impuestos y pagos.
"""

from django.db import models

from common.models import TenantModel, primary_key

# cat_estado_venta
SALE_COMPLETED = 1
SALE_CANCELLED = 2

# cat_tipo_metodo_pago
PAYMENT_TYPE_CASH = 1
PAYMENT_TYPE_CARD = 2
PAYMENT_TYPE_TRANSFER = 3
PAYMENT_TYPE_CREDIT = 5

MONEY_DIGITS = 14
MONEY_DECIMALS = 2


class PaymentMethod(TenantModel):
    """Forma de pago del negocio."""

    id = primary_key("metodo_pago")
    payment_type_id = models.SmallIntegerField(db_column="id_tipo_metodo_pago_fk")
    name = models.CharField(db_column="nombre", max_length=60)

    class Meta(TenantModel.Meta):
        db_table = "ope_metodo_pago"
        ordering = ("payment_type_id", "name")


class Sale(TenantModel):
    """Venta. Solo se agrega: cancelarla cambia su estado."""

    id = primary_key("venta")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    device_id = models.UUIDField(db_column="id_dispositivo_fk")
    customer_id = models.UUIDField(db_column="id_cliente_fk", null=True, blank=True)
    seller_id = models.UUIDField(db_column="id_usuario_vendedor_fk")
    state_id = models.SmallIntegerField(db_column="id_estado_venta_fk", default=SALE_COMPLETED)
    folio = models.CharField(max_length=30)
    sequence = models.IntegerField(db_column="consecutivo")
    subtotal = models.DecimalField(max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS)
    discount_total = models.DecimalField(
        db_column="total_descuento", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    tax_total = models.DecimalField(
        db_column="total_impuesto", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    total = models.DecimalField(max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS)
    paid_total = models.DecimalField(
        db_column="total_pagado", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    change = models.DecimalField(
        db_column="cambio", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    occurred_at = models.DateTimeField(db_column="ocurrida_en")
    notes = models.TextField(db_column="notas", null=True, blank=True)
    cancelled_at = models.DateTimeField(db_column="cancelada_en", null=True, blank=True)
    cancellation_reason = models.CharField(
        db_column="motivo_cancelacion", max_length=200, null=True, blank=True
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_venta"
        ordering = ("-occurred_at", "-id")


class SaleLine(TenantModel):
    """Partida, con la foto del producto al vender. `total` incluye descuento e impuestos."""

    id = primary_key("venta_partida")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    sale = models.ForeignKey(
        Sale, on_delete=models.DO_NOTHING, db_column="id_venta_fk", related_name="lines"
    )
    variant_id = models.UUIDField(db_column="id_variante_fk")
    description = models.CharField(db_column="descripcion", max_length=260)
    quantity = models.DecimalField(db_column="cantidad", max_digits=14, decimal_places=3)
    unit_price = models.DecimalField(
        db_column="precio_unitario", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    discount = models.DecimalField(
        db_column="importe_descuento", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    tax = models.DecimalField(
        db_column="importe_impuesto", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    total = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    unit_cost = models.DecimalField(db_column="costo_unitario", max_digits=14, decimal_places=4)

    class Meta(TenantModel.Meta):
        db_table = "ope_venta_partida"
        ordering = ("id",)


class SaleLineTax(TenantModel):
    """Impuesto cobrado en una partida, con la tasa que tenía al vender."""

    id = primary_key("venta_partida_impuesto")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    line = models.ForeignKey(
        SaleLine, on_delete=models.DO_NOTHING, db_column="id_venta_partida_fk", related_name="taxes"
    )
    tax_id = models.UUIDField(db_column="id_impuesto_fk")
    rate = models.DecimalField(db_column="tasa", max_digits=7, decimal_places=4)
    amount = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_venta_partida_impuesto"
        ordering = ("id",)


class SalePayment(TenantModel):
    """Pago de una venta. Puede haber varios."""

    id = primary_key("venta_pago")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    sale = models.ForeignKey(
        Sale, on_delete=models.DO_NOTHING, db_column="id_venta_fk", related_name="payments"
    )
    payment_method = models.ForeignKey(
        PaymentMethod,
        on_delete=models.DO_NOTHING,
        db_column="id_metodo_pago_fk",
        related_name="+",
    )
    amount = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    reference = models.CharField(db_column="referencia", max_length=80, null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "ope_venta_pago"
        ordering = ("id",)
