"""Modelos del módulo `messaging`: la plantilla del ticket y sus envíos."""

from django.db import models

from common.encryption import EncryptedModelMixin, EncryptedText, normalize_phone
from common.models import TenantModel, primary_key

# cat_estado_envio
DELIVERY_PENDING = 1
DELIVERY_SENT = 2
DELIVERY_FAILED = 3
DELIVERY_OMITTED = 4

# cat_motivo_omision
OMITTED_NO_PHONE = 1
OMITTED_NO_CONSENT = 2
OMITTED_CANCELLED_SALE = 3
OMITTED_LATE_SALE = 4
OMITTED_DAILY_LIMIT = 5

SECTION_MAX_LENGTH = 500
BODY_MAX_LENGTH = 2000
ERROR_MAX_LENGTH = 120


class TicketTemplate(TenantModel):
    """Plantilla del ticket. Hoy cada negocio tiene una sola, la predeterminada."""

    id = primary_key("plantilla_ticket")
    name = models.CharField(db_column="nombre", max_length=80)
    header = models.CharField(
        db_column="encabezado", max_length=SECTION_MAX_LENGTH, null=True, blank=True
    )
    body = models.CharField(db_column="cuerpo", max_length=BODY_MAX_LENGTH)
    footer = models.CharField(db_column="pie", max_length=SECTION_MAX_LENGTH, null=True, blank=True)
    template_version = models.IntegerField(db_column="version_plantilla", default=1, editable=False)
    is_default = models.BooleanField(db_column="es_predeterminada", default=False, editable=False)

    class Meta(TenantModel.Meta):
        db_table = "ope_plantilla_ticket"


class TicketDelivery(TenantModel):
    """Envío del ticket de una venta, con su resultado.

    Baja a los dispositivos: el teléfono y el texto van en `TicketDeliveryContent`.
    """

    id = primary_key("envio_ticket")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    sale_id = models.UUIDField(db_column="id_venta_fk")
    template = models.ForeignKey(
        TicketTemplate,
        on_delete=models.DO_NOTHING,
        db_column="id_plantilla_ticket_fk",
        related_name="+",
        null=True,
    )
    template_version = models.IntegerField(db_column="version_plantilla", null=True)
    state_id = models.SmallIntegerField(db_column="id_estado_envio_fk", default=DELIVERY_PENDING)
    omission_reason_id = models.SmallIntegerField(db_column="id_motivo_omision_fk", null=True)
    is_manual = models.BooleanField(db_column="es_manual", default=False)
    is_simulated = models.BooleanField(db_column="es_simulado", default=False)
    attempts = models.IntegerField(db_column="intentos", default=0)
    last_attempt_at = models.DateTimeField(db_column="ultimo_intento_en", null=True)
    next_attempt_at = models.DateTimeField(db_column="proximo_intento_en", null=True)
    sent_at = models.DateTimeField(db_column="enviado_en", null=True)
    external_id = models.CharField(db_column="id_externo", max_length=120, null=True)
    last_error = models.CharField(db_column="ultimo_error", max_length=ERROR_MAX_LENGTH, null=True)
    idempotency_key = models.CharField(db_column="llave_idempotencia", max_length=100)

    class Meta(TenantModel.Meta):
        db_table = "ope_envio_ticket"


class TicketDeliveryContent(EncryptedModelMixin, TenantModel):
    """A quién se mandó y qué decía. Solo vive en el servidor."""

    id = primary_key("envio_ticket_contenido")
    delivery = models.OneToOneField(
        TicketDelivery,
        on_delete=models.DO_NOTHING,
        db_column="id_envio_ticket_fk",
        related_name="+",
    )
    phone_encrypted = models.BinaryField(db_column="telefono_destino_cifrado", editable=False)
    phone = EncryptedText("phone_encrypted", normalize=normalize_phone)
    text = models.TextField(db_column="texto")

    class Meta(TenantModel.Meta):
        db_table = "ope_envio_ticket_contenido"
