"""Sincronización con PowerSync.

PowerSync baja a cada dispositivo los datos de su negocio y la app escribe sin
conexión. Este módulo hace las dos cosas que PowerSync le pide a la API:

- Firmar el token con que la app se conecta a PowerSync. Lleva el negocio y las
  sucursales de la persona, y con ellos PowerSync decide qué datos le baja.
- Aplicar los cambios que la app hizo sin conexión. Cada uno pasa por el viewset
  de su recurso: mismos permisos, mismas validaciones y mismo servicio que la API.
"""

import base64
import hashlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.conf import settings
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from common import idempotency, tenancy
from common.auth import Principal
from common.constants import ORIGIN_SYNC
from common.errors import DomainError, NotFoundError, VersionConflictError, exception_handler
from common.viewsets import ResourceViewSet, syncable_viewset
from modules.org import services as org

ALGORITHM = "EdDSA"
KEY_ID_LENGTH = 16

ACTION_CREATE = "create"
ACTION_UPDATE = "update"
ACTION_DEACTIVATE = "deactivate"
# Cada acción de la app con la acción del viewset que la aplica y su método HTTP,
# para respetar lo que cada recurso publica (una venta no se edita).
VIEWSET_ACTIONS: dict[str, tuple[str, str]] = {
    ACTION_CREATE: ("create", "post"),
    ACTION_UPDATE: ("partial_update", "patch"),
    ACTION_DEACTIVATE: ("destroy", "delete"),
}

ACCEPTED = "accepted"
REJECTED = "rejected"
REJECTED_BEFORE = "Este cambio ya se había recibido y rechazado."
NOT_SYNCABLE_CODE = "recurso_no_sincronizable"
NOT_SYNCABLE_MESSAGE = "Ese recurso no se cambia sin conexión."


class ActionNotAllowedError(DomainError):
    status_code = status.HTTP_405_METHOD_NOT_ALLOWED
    default_code = "accion_no_permitida"
    default_detail = "Ese recurso no admite ese cambio."


# --- Token de PowerSync -------------------------------------------------------


def _private_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(settings.SYNC_SIGNING_KEY)


def _public_bytes() -> bytes:
    return _private_key().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def _base64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def key_id() -> str:
    """Identificador de la llave: cambia solo si cambia la llave."""
    return hashlib.sha256(_public_bytes()).hexdigest()[:KEY_ID_LENGTH]


def public_jwks() -> dict[str, list[dict[str, str]]]:
    """La llave pública, en el formato que PowerSync descarga para validar el token."""
    return {
        "keys": [
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "alg": ALGORITHM,
                "use": "sig",
                "kid": key_id(),
                "x": _base64url(_public_bytes()),
            }
        ]
    }


@dataclass(frozen=True)
class SyncToken:
    token: str
    expires_at: datetime
    endpoint: str


def issue_token(principal: Principal) -> SyncToken:
    """Token corto para PowerSync. El negocio y las sucursales salen de la sesión,
    nunca de lo que envíe la app."""
    issued_at = timezone.now()
    expires_at = issued_at + timedelta(minutes=settings.SYNC_TOKEN_MINUTES)
    branches = org.branch_ids() if principal.all_branches else principal.branch_ids
    claims = {
        "sub": str(principal.user_id),
        "aud": settings.POWERSYNC_URL,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "tenant_id": str(principal.tenant_id),
        "branch_ids": sorted(str(branch) for branch in branches),
        "device_id": str(principal.device_id) if principal.device_id else None,
    }
    token = jwt.encode(claims, _private_key(), algorithm=ALGORITHM, headers={"kid": key_id()})
    return SyncToken(token=token, expires_at=expires_at, endpoint=settings.POWERSYNC_URL)


# --- Cambios hechos sin conexión ---------------------------------------------


@dataclass(frozen=True)
class Operation:
    """Un cambio que la app hizo sin conexión.

    `key` es la llave de idempotencia: PowerSync reenvía todo lo pendiente si no
    recibe respuesta, y con ella un cambio ya aplicado no se repite.
    """

    key: str
    table: str
    action: str
    id: uuid.UUID
    payload: dict[str, Any]


def apply_all(request: Request, operations: Iterable[Operation]) -> list[dict[str, Any]]:
    """Aplica los cambios en orden y devuelve el resultado de cada uno.

    Un cambio rechazado (sin permiso, datos inválidos, otra persona lo cambió
    antes) no detiene a los demás: se informa y la app lo da por atendido. Un
    error inesperado sí se propaga, para que la app reintente todo después.
    """
    context = replace(tenancy.current(), origin=ORIGIN_SYNC)
    with tenancy.session(context):
        return [_apply(request, operation) for operation in operations]


def _apply(request: Request, operation: Operation) -> dict[str, Any]:
    result: dict[str, Any] = {"key": operation.key, "id": operation.id}
    body_hash = idempotency.request_hash(
        {"action": operation.action, "id": operation.id, "payload": operation.payload}
    )
    try:
        previous = idempotency.find(operation.key, operation.table, body_hash)
    except idempotency.IdempotencyKeyReusedError as reused:
        return {**result, "status": REJECTED, "error": _error(reused.default_code, str(reused))}
    if previous is not None:
        if previous.rejection_reason:
            before = _error(previous.rejection_reason, REJECTED_BEFORE)
            return {**result, "status": REJECTED, "error": before}
        return {**result, "status": ACCEPTED}

    viewset_class = syncable_viewset(operation.table)
    rejection: dict[str, Any] | None
    if viewset_class is None:
        rejection = {"error": _error(NOT_SYNCABLE_CODE, NOT_SYNCABLE_MESSAGE)}
    else:
        rejection = _run(viewset_class, request, operation)
    idempotency.record(
        operation.key,
        operation.table,
        body_hash,
        record_id=operation.id,
        rejection_reason=rejection["error"]["code"] if rejection else None,
    )
    if rejection is None:
        return {**result, "status": ACCEPTED}
    return {**result, "status": REJECTED, **rejection}


def _run(
    viewset_class: type[ResourceViewSet[Any]], request: Request, operation: Operation
) -> dict[str, Any] | None:
    """Aplica un cambio en su propio punto de guardado. Si se rechaza, se deshace
    solo ese cambio y se devuelve el motivo con la forma de error de la API."""
    view = _view_for(viewset_class, request, operation)
    with transaction.atomic():
        try:
            _dispatch(view, operation)
        except Exception as error:
            # El manejador de la API marca para deshacer este punto de guardado.
            response = exception_handler(error, {})
            if response is None:
                raise
            rejection: dict[str, Any] = {"error": _error_from(response)}
        else:
            return None
    if rejection["error"]["code"] == VersionConflictError.default_code:
        # Gana lo que ya está guardado, y la app recibe cómo quedó.
        rejection["current"] = _current_record(view, operation.id)
    return rejection


def _view_for(
    viewset_class: type[ResourceViewSet[Any]], request: Request, operation: Operation
) -> ResourceViewSet[Any]:
    """El viewset del recurso, preparado como si atendiera la petición del cambio."""
    view = viewset_class()
    view.request = request
    view.args = ()
    view.kwargs = {view.lookup_url_kwarg or view.lookup_field: str(operation.id)}
    view.format_kwarg = None
    view.action = VIEWSET_ACTIONS[operation.action][0]
    view.headers = {}
    return view


def _dispatch(view: ResourceViewSet[Any], operation: Operation) -> None:
    method = VIEWSET_ACTIONS[operation.action][1]
    inactivates = operation.action == ACTION_DEACTIVATE
    if method not in view.http_method_names or (inactivates and not view.supports_inactivation):
        raise ActionNotAllowedError()
    view.check_permissions(view.request)
    if operation.action == ACTION_CREATE:
        serializer = view.get_serializer(data={**operation.payload, "id": str(operation.id)})
        serializer.is_valid(raise_exception=True)
        view.perform_create(serializer)
    elif operation.action == ACTION_UPDATE:
        serializer = view.get_serializer(_existing(view), data=operation.payload, partial=True)
        serializer.is_valid(raise_exception=True)
        view.perform_update(serializer)
    else:
        view.perform_destroy(_checked_for_deactivation(view, operation))


def _existing(view: ResourceViewSet[Any]) -> Any:
    """El registro que se cambia. Uno de otro negocio tampoco existe para quien sube."""
    try:
        return view.get_object()
    except Http404 as missing:
        raise NotFoundError() from missing


def _checked_for_deactivation(view: ResourceViewSet[Any], operation: Operation) -> Any:
    """El registro que se inactiva. Si el dispositivo manda la `version` que conocía,
    se valida igual que al editar y se comprueba con el registro bloqueado, antes
    de las reglas del recurso: si otra persona lo cambió, gana lo ya guardado y el
    registro sigue activo. Sin versión, se inactiva como lo hace la API."""
    instance = _existing(view)
    if operation.payload.get("version") is None:
        return instance
    serializer = view.get_serializer(
        instance, data={"version": operation.payload["version"]}, partial=True
    )
    serializer.is_valid(raise_exception=True)
    return view.get_service().lock(instance, expected_version=serializer.validated_data["version"])


def _current_record(view: ResourceViewSet[Any], record_id: uuid.UUID) -> Any:
    instance = view.get_service().get(record_id, include_inactive=True)
    return view.get_serializer(instance).data


def _error(code: str, message: str) -> dict[str, Any]:
    return {"code": code, "message": message}


def _error_from(response: Response) -> dict[str, Any]:
    body: dict[str, Any] = dict(response.data or {})
    return {key: body[key] for key in ("code", "message", "fields", "data") if key in body}
