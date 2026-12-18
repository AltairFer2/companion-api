"""Modelos del módulo `customers`.

Clientes del negocio, con su teléfono y su correo cifrados.
"""

from django.db import models

from common.encryption import (
    EncryptedModelMixin,
    EncryptedText,
    normalize_email,
    normalize_phone,
)
from common.models import TenantModel, primary_key


class Customer(EncryptedModelMixin, TenantModel):
    """Cliente. No lleva RFC ni datos fiscales."""

    id = primary_key("cliente")
    name = models.CharField(db_column="nombre", max_length=150)
    phone_encrypted = models.BinaryField(db_column="telefono_cifrado", null=True, editable=False)
    phone_fingerprint = models.BinaryField(db_column="telefono_huella", null=True, editable=False)
    phone = EncryptedText(
        "phone_encrypted", fingerprint="phone_fingerprint", normalize=normalize_phone
    )
    email_encrypted = models.BinaryField(db_column="correo_cifrado", null=True, editable=False)
    email_fingerprint = models.BinaryField(db_column="correo_huella", null=True, editable=False)
    email = EncryptedText(
        "email_encrypted", fingerprint="email_fingerprint", normalize=normalize_email
    )
    accepts_whatsapp = models.BooleanField(db_column="acepta_whatsapp", default=False)
    accepted_whatsapp_at = models.DateTimeField(
        db_column="acepto_whatsapp_en", null=True, blank=True, editable=False
    )
    # Solo un cliente con el crédito activo puede recibirlo. Límite 0: sin límite.
    credit_enabled = models.BooleanField(db_column="credito_activo", default=False)
    credit_limit = models.DecimalField(
        db_column="limite_credito", max_digits=14, decimal_places=2, default=0
    )
    # Tasa fija sobre el total de cada crédito del cliente: 0 o de 2 a 30 %.
    credit_rate = models.DecimalField(
        db_column="tasa_credito", max_digits=5, decimal_places=2, default=0
    )
    # Un cliente VIP recibe su descuento en las partidas que no traen uno propio.
    is_vip = models.BooleanField(db_column="es_vip", default=False)
    discount_rate = models.DecimalField(
        db_column="porcentaje_descuento", max_digits=5, decimal_places=2, default=0
    )
    notes = models.TextField(db_column="notas", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "ope_cliente"
        ordering = ("name",)
