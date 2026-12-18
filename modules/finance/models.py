"""Modelos del módulo `finance`.

Créditos a clientes con su calendario de pagos y sus abonos. Más adelante:
gastos y cuentas por pagar con sus pagos.
"""

from django.db import models

from common.models import TenantModel, primary_key

# cat_estado_credito
CREDIT_ACTIVE = 1
CREDIT_PAID = 2
CREDIT_CANCELLED = 3

# cat_tipo_plazo_credito
TERM_PAYMENTS = 1
TERM_DEADLINE = 2

# cat_frecuencia_pago
FREQUENCY_WEEKLY = 1
FREQUENCY_BIWEEKLY = 2
FREQUENCY_MONTHLY = 3

MONEY_DIGITS = 14
MONEY_DECIMALS = 2


class Credit(TenantModel):
    """Crédito de un cliente. El total es el importe más su interés fijo.

    El saldo no se guarda: es el total menos los abonos.
    """

    id = primary_key("credito")
    branch_id = models.UUIDField(db_column="id_sucursal_fk", null=True, blank=True)
    customer_id = models.UUIDField(db_column="id_cliente_fk")
    sale_id = models.UUIDField(db_column="id_venta_fk", null=True, blank=True)
    state_id = models.SmallIntegerField(db_column="id_estado_credito_fk", default=CREDIT_ACTIVE)
    folio = models.CharField(max_length=30)
    sequence = models.IntegerField(db_column="consecutivo")
    concept = models.CharField(db_column="concepto", max_length=200)
    amount = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    rate = models.DecimalField(db_column="tasa", max_digits=5, decimal_places=2)
    interest = models.DecimalField(
        db_column="importe_interes", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    total = models.DecimalField(max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS)
    term_type_id = models.SmallIntegerField(db_column="id_tipo_plazo_credito_fk")
    number_of_payments = models.SmallIntegerField(db_column="numero_pagos", null=True, blank=True)
    frequency_id = models.SmallIntegerField(
        db_column="id_frecuencia_pago_fk", null=True, blank=True
    )
    deadline = models.DateField(db_column="fecha_limite")
    granted_at = models.DateTimeField(db_column="otorgado_en")
    paid_at = models.DateTimeField(db_column="liquidado_en", null=True, blank=True)
    cancelled_at = models.DateTimeField(db_column="cancelado_en", null=True, blank=True)
    cancellation_reason = models.CharField(
        db_column="motivo_cancelacion", max_length=200, null=True, blank=True
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_credito"
        ordering = ("-granted_at", "-id")


class ScheduledPayment(TenantModel):
    """Pago acordado al otorgar el crédito. Si está cubierto se calcula con los abonos."""

    id = primary_key("credito_pago_programado")
    credit = models.ForeignKey(
        Credit, on_delete=models.DO_NOTHING, db_column="id_credito_fk", related_name="schedule"
    )
    number = models.SmallIntegerField(db_column="numero")
    due_date = models.DateField(db_column="vence_en")
    amount = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_credito_pago_programado"
        ordering = ("number",)


class CreditPayment(TenantModel):
    """Abono a un crédito. Solo se agrega, con el saldo antes y después."""

    id = primary_key("credito_abono")
    branch_id = models.UUIDField(db_column="id_sucursal_fk", null=True, blank=True)
    credit = models.ForeignKey(
        Credit, on_delete=models.DO_NOTHING, db_column="id_credito_fk", related_name="payments"
    )
    payment_type_id = models.SmallIntegerField(db_column="id_tipo_metodo_pago_fk")
    sequence = models.SmallIntegerField(db_column="consecutivo")
    amount = models.DecimalField(
        db_column="importe", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    previous_balance = models.DecimalField(
        db_column="saldo_anterior", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    new_balance = models.DecimalField(
        db_column="saldo_nuevo", max_digits=MONEY_DIGITS, decimal_places=MONEY_DECIMALS
    )
    reference = models.CharField(db_column="referencia", max_length=80, null=True, blank=True)
    notes = models.CharField(db_column="notas", max_length=200, null=True, blank=True)
    occurred_at = models.DateTimeField(db_column="ocurrido_en")

    class Meta(TenantModel.Meta):
        db_table = "ope_credito_abono"
        ordering = ("sequence",)
