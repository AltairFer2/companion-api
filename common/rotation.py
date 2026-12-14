"""Rotación automática de la llave que da la segunda capa de cifrado.

Al rotar se crea una llave nueva y, por lotes, cada dato sensible se descifra
(las dos capas) y se vuelve a cifrar con ella. Cuando ya ningún registro usa
una llave anterior, esta se retira. Si el proceso se interrumpe, continúa
donde se quedó.
"""

import logging
import uuid
from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from common import encryption, tenancy
from common.constants import (
    ORIGIN_KEY_ROTATION,
    ROTATION_COMPLETED,
    ROTATION_FAILED,
    ROTATION_IN_PROGRESS,
)
from common.models import EncryptionKey, KeyRotation

logger = logging.getLogger(__name__)

ROTATION_DAYS_PROPERTY = "dias_rotacion_llave_cifrado"
DEFAULT_BATCH_SIZE = 500

_ROTATION_CONTEXT = tenancy.SessionContext(origin=ORIGIN_KEY_ROTATION)


def _rotation_days() -> int:
    """Cada cuántos días se rota, según la propiedad de la plataforma."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT valor_predeterminado FROM sis.sis_propiedad WHERE clave = %s",
            [ROTATION_DAYS_PROPERTY],
        )
        row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"Falta la propiedad {ROTATION_DAYS_PROPERTY}.")
    return int(row[0])


def _tenant_ids() -> list[uuid.UUID]:
    """Todos los negocios, activos o no: sus datos también se vuelven a cifrar."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT id_negocio_pk FROM sis.sis_negocio")
        return [row[0] for row in cursor.fetchall()]


def is_due() -> bool:
    """Si la llave vigente ya cumplió los días configurados."""
    with transaction.atomic(), tenancy.session(_ROTATION_CONTEXT):
        unfinished = KeyRotation.objects.exclude(state_id=ROTATION_COMPLETED).exists()
        key = encryption.current_key()
        return unfinished or key.activated_at + timedelta(days=_rotation_days()) <= timezone.now()


def _start_or_resume() -> KeyRotation:
    """Retoma la rotación pendiente o abre una nueva con su llave.

    Desde que esto se confirma, todo dato nuevo se cifra con la llave nueva.
    """
    with transaction.atomic(), tenancy.session(_ROTATION_CONTEXT):
        pending: KeyRotation | None = (
            KeyRotation.objects.exclude(state_id=ROTATION_COMPLETED).order_by("-started_at").first()
        )
        if pending is not None:
            pending.state_id = ROTATION_IN_PROGRESS
            pending.last_error = None
            pending.save(update_fields=["state_id", "last_error"])
            return pending
        previous_key = encryption.current_key()
        rotation: KeyRotation = KeyRotation.objects.create(
            previous_key=previous_key,
            new_key=encryption.create_key(),
            state_id=ROTATION_IN_PROGRESS,
            started_at=timezone.now(),
        )
        return rotation


def _reencrypt_all(new_key: EncryptionKey, batch_size: int) -> int:
    """Recorre cada tabla con datos sensibles. Una transacción por lote."""
    processed = 0
    for model in encryption.encrypted_models():
        # Una tabla de negocio solo se ve negocio por negocio; una global, de una vez.
        scopes: list[uuid.UUID | None] = (
            list(_tenant_ids()) if encryption.is_tenant_model(model) else [None]
        )
        for tenant_id in scopes:
            context = tenancy.SessionContext(tenant_id=tenant_id, origin=ORIGIN_KEY_ROTATION)
            while True:
                with transaction.atomic(), tenancy.session(context):
                    done = encryption.reencrypt_batch(model, new_key, batch_size)
                if done == 0:
                    break
                processed += done
    return processed


def _finish(rotation: KeyRotation, processed: int) -> KeyRotation:
    with transaction.atomic(), tenancy.session(_ROTATION_CONTEXT):
        for old_key in EncryptionKey.objects.exclude(pk=rotation.new_key_id):
            encryption.retire_key(old_key)
        rotation.state_id = ROTATION_COMPLETED
        rotation.finished_at = timezone.now()
        rotation.processed_records += processed
        rotation.save(update_fields=["state_id", "finished_at", "processed_records"])
    return rotation


def _fail(rotation: KeyRotation, error_name: str) -> None:
    with transaction.atomic(), tenancy.session(_ROTATION_CONTEXT):
        rotation.state_id = ROTATION_FAILED
        # Solo la clase del error: su mensaje podría traer datos de personas.
        rotation.last_error = error_name
        rotation.save(update_fields=["state_id", "last_error"])


def rotate(batch_size: int = DEFAULT_BATCH_SIZE) -> KeyRotation:
    """Rota la llave ahora. Si había una rotación a medias, la termina."""
    rotation = _start_or_resume()
    try:
        processed = _reencrypt_all(rotation.new_key, batch_size)
    except Exception as error:
        logger.exception("Falló la rotación de llaves %s", rotation.id)
        _fail(rotation, type(error).__name__)
        raise
    return _finish(rotation, processed)


def rotate_if_due(batch_size: int = DEFAULT_BATCH_SIZE) -> KeyRotation | None:
    return rotate(batch_size) if is_due() else None
