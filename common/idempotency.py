"""Idempotencia de las operaciones que crean algo.

Una petición con el encabezado `Idempotency-Key` se guarda con su resultado.
Reenviarla devuelve lo mismo sin repetirla. De la respuesta solo se guarda a
qué registro corresponde: así nunca queda un dato sensible en claro aquí.
"""

import hashlib
import json
import uuid
from typing import Any

from rest_framework.utils.encoders import JSONEncoder

from common import tenancy
from common.constants import ORIGIN_IDS, RESULT_ACCEPTED, RESULT_REJECTED
from common.errors import DomainError
from common.models import IdempotencyKey

HEADER = "Idempotency-Key"
MAX_KEY_LENGTH = 100


class IdempotencyKeyReusedError(DomainError):
    default_code = "llave_idempotencia_reutilizada"
    default_detail = "Esa llave de idempotencia ya se usó con otros datos."


def request_hash(data: Any) -> str:
    """Huella del cuerpo de la petición, para detectar una llave reutilizada."""
    canonical = json.dumps(data, sort_keys=True, cls=JSONEncoder, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def find(key: str, resource: str, body_hash: str) -> IdempotencyKey | None:
    """Devuelve la operación ya recibida con esa llave, si existe."""
    existing: IdempotencyKey | None = IdempotencyKey.all_objects.filter(key=key).first()
    if existing is None:
        return None
    if existing.resource != resource or existing.request_hash != body_hash:
        raise IdempotencyKeyReusedError()
    return existing


def record(
    key: str,
    resource: str,
    body_hash: str,
    *,
    record_id: uuid.UUID | None,
    rejection_reason: str | None = None,
) -> IdempotencyKey:
    context = tenancy.current()
    entry: IdempotencyKey = IdempotencyKey.all_objects.create(
        key=key,
        origin_id=ORIGIN_IDS[context.origin],
        device_id=context.device_id,
        resource=resource,
        record_id=record_id,
        request_hash=body_hash,
        result_id=RESULT_REJECTED if rejection_reason else RESULT_ACCEPTED,
        rejection_reason=rejection_reason,
    )
    return entry
