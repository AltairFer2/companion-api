"""Modelos base.

Los modelos solo leen y escriben tablas que ya existen: la estructura vive en
`migraciones/`, en SQL. Cada modelo declara a qué tabla y a qué columnas en
español corresponde.
"""

import uuid
from typing import Any, ClassVar, Self

from django.db import models
from django.db.models.functions import Now

from common import tenancy
from common.constants import (
    EVENT_PENDING,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
    SYSTEM_USER_ID,
)


class DeletionNotAllowedError(RuntimeError):
    """Nunca se borra un registro: se inactiva."""


def primary_key(table: str) -> models.UUIDField[uuid.UUID, uuid.UUID]:
    """Llave primaria UUIDv7 en la columna `id_<tabla>_pk`.

    La genera quien crea el registro, incluido un dispositivo sin conexión, así
    que el campo se puede enviar al crear.
    """
    return models.UUIDField(primary_key=True, db_column=f"id_{table}_pk", default=uuid.uuid7)


class NoDeleteQuerySet(models.QuerySet[Any]):
    def delete(self) -> tuple[int, dict[str, int]]:
        raise DeletionNotAllowedError("Los registros no se borran: se inactivan.")


class ActiveManager(models.Manager[Any]):
    """Devuelve solo lo activo, que es lo único que muestra el frontend."""

    def get_queryset(self) -> models.QuerySet[Any]:
        return NoDeleteQuerySet(self.model, using=self._db).filter(status_id=STATUS_ACTIVE)


class AllManager(models.Manager[Any]):
    """Incluye lo inactivo. Para reactivar, validar unicidad y dar mantenimiento."""

    def get_queryset(self) -> models.QuerySet[Any]:
        return NoDeleteQuerySet(self.model, using=self._db)


class BaseModel(models.Model):
    """Columnas comunes a toda tabla.

    `version` y los cuatro campos de auditoría los llena la base con un
    disparador; aquí solo se leen. Por eso se declaran con un valor
    predeterminado de base: Django los omite al insertar y los recibe de vuelta.
    """

    status_id = models.SmallIntegerField(db_column="id_estatus_fk", default=STATUS_ACTIVE)
    version = models.IntegerField(db_default=1, editable=False)
    created_by = models.UUIDField(db_column="creado_por", db_default=SYSTEM_USER_ID, editable=False)
    created_at = models.DateTimeField(db_column="creado_en", db_default=Now(), editable=False)
    updated_by = models.UUIDField(
        db_column="actualizado_por", db_default=SYSTEM_USER_ID, editable=False
    )
    updated_at = models.DateTimeField(db_column="actualizado_en", db_default=Now(), editable=False)

    objects: ClassVar[models.Manager[Any]] = ActiveManager()
    all_objects: ClassVar[models.Manager[Any]] = AllManager()

    class Meta:
        abstract = True
        managed = False
        base_manager_name = "all_objects"

    @property
    def is_active(self) -> bool:
        return self.status_id == STATUS_ACTIVE

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise DeletionNotAllowedError("Los registros no se borran: se inactivan.")

    def set_active(self, active: bool) -> Self:
        """Inactiva o reactiva el registro. Sustituye al borrado."""
        self.status_id = STATUS_ACTIVE if active else STATUS_INACTIVE
        self.save(update_fields=["status_id"])
        self.refresh_from_db(fields=AUDIT_FIELDS)
        return self


AUDIT_FIELDS = ["version", "created_by", "created_at", "updated_by", "updated_at"]


class TenantModel(BaseModel):
    """Tabla que pertenece a un negocio: lleva `id_negocio_fk`.

    El negocio se toma de la transacción al guardar; nunca de lo que envía el
    cliente. El aislamiento lo impone la base con Row-Level Security: una
    consulta solo ve las filas del negocio de la transacción, aunque al código
    se le olvide filtrar.
    """

    tenant_id = models.UUIDField(db_column="id_negocio_fk", editable=False)

    class Meta(BaseModel.Meta):
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.tenant_id is None:
            self.tenant_id = tenancy.current_tenant_id()
        super().save(*args, **kwargs)


# --- Tablas de infraestructura que administra la capa común ------------------


class PendingEvent(TenantModel):
    """Evento por publicar, escrito en la misma transacción que su cambio."""

    id = primary_key("evento_pendiente")
    event_type_id = models.SmallIntegerField(db_column="id_tipo_evento_fk")
    source_id = models.UUIDField(db_column="id_registro_origen")
    payload = models.JSONField(db_column="contenido")
    occurred_at = models.DateTimeField(db_column="ocurrido_en")
    state_id = models.SmallIntegerField(db_column="id_estado_evento_fk", default=EVENT_PENDING)
    attempts = models.IntegerField(db_column="intentos", default=0)
    last_error = models.TextField(db_column="ultimo_error", null=True, blank=True)
    published_at = models.DateTimeField(db_column="publicado_en", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "sis_evento_pendiente"


class IdempotencyKey(TenantModel):
    """Operación ya recibida. Reenviarla devuelve lo mismo sin repetirla."""

    id = primary_key("llave_idempotencia")
    key = models.CharField(db_column="llave", max_length=100)
    origin_id = models.SmallIntegerField(db_column="id_origen_operacion_fk")
    device_id = models.UUIDField(db_column="id_dispositivo_fk", null=True, blank=True)
    resource = models.CharField(db_column="recurso", max_length=80)
    record_id = models.UUIDField(db_column="id_registro", null=True, blank=True)
    request_hash = models.CharField(db_column="hash_peticion", max_length=64)
    result_id = models.SmallIntegerField(db_column="id_resultado_operacion_fk")
    rejection_reason = models.TextField(db_column="motivo_rechazo", null=True, blank=True)
    response = models.JSONField(db_column="respuesta", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "sis_llave_idempotencia"


class EncryptionKey(BaseModel):
    """Llave de rotación: la segunda capa de cifrado. Se guarda envuelta."""

    id = primary_key("llave_cifrado")
    number = models.IntegerField(db_column="numero")
    wrapped_key = models.BinaryField(db_column="llave_envuelta")
    activated_at = models.DateTimeField(db_column="activada_en")
    retired_at = models.DateTimeField(db_column="retirada_en", null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "sis_llave_cifrado"


class KeyRotation(BaseModel):
    """Una rotación de llaves, con su avance."""

    id = primary_key("rotacion_llave")
    previous_key = models.ForeignKey(
        EncryptionKey,
        on_delete=models.DO_NOTHING,
        db_column="id_llave_cifrado_anterior_fk",
        related_name="+",
    )
    new_key = models.ForeignKey(
        EncryptionKey,
        on_delete=models.DO_NOTHING,
        db_column="id_llave_cifrado_nueva_fk",
        related_name="+",
    )
    state_id = models.SmallIntegerField(db_column="id_estado_rotacion_fk")
    started_at = models.DateTimeField(db_column="iniciada_en")
    finished_at = models.DateTimeField(db_column="terminada_en", null=True, blank=True)
    processed_records = models.IntegerField(db_column="registros_procesados", default=0)
    last_error = models.TextField(db_column="ultimo_error", null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "sis_rotacion_llave"
