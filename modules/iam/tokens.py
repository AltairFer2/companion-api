"""Tokens propios de Mitsu.

Después del intercambio, toda llamada usa el token de acceso de Mitsu, nunca
el de Firebase. El token de renovación es un secreto aleatorio del que la base
solo guarda su hash.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import jwt
from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "acceso"  # noqa: S105 - es el nombre del tipo de token, no un secreto
SYNC_TOKEN_TYPE = "sincronizacion"  # noqa: S105
SECRET_BYTES = 32


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    session_id: uuid.UUID
    device_id: uuid.UUID | None


def issue_access_token(claims: AccessClaims) -> tuple[str, int]:
    """Devuelve el token de acceso y los segundos que dura."""
    now = timezone.now()
    lifetime = timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
    payload: dict[str, Any] = {
        "typ": ACCESS_TOKEN_TYPE,
        "sub": str(claims.user_id),
        "tid": str(claims.tenant_id),
        "sid": str(claims.session_id),
        "iat": now,
        "exp": now + lifetime,
    }
    if claims.device_id is not None:
        payload["did"] = str(claims.device_id)
    token = jwt.encode(payload, settings.TOKEN_SIGNING_KEY, algorithm=ALGORITHM)
    return token, int(lifetime.total_seconds())


def read_access_token(token: str) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.TOKEN_SIGNING_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub", "tid", "sid", "typ"]},
        )
        if payload["typ"] != ACCESS_TOKEN_TYPE:
            raise AuthenticationFailed("El token no es de acceso.")
        return AccessClaims(
            user_id=uuid.UUID(payload["sub"]),
            tenant_id=uuid.UUID(payload["tid"]),
            session_id=uuid.UUID(payload["sid"]),
            device_id=uuid.UUID(payload["did"]) if payload.get("did") else None,
        )
    except (jwt.PyJWTError, ValueError, KeyError) as error:
        raise AuthenticationFailed("El token de acceso no es válido o ya venció.") from error


def new_secret() -> str:
    """Secreto aleatorio para un token de renovación, una invitación o un dispositivo."""
    return secrets.token_urlsafe(SECRET_BYTES)


def hash_secret(secret: str) -> str:
    """Hash de un secreto de alta entropía. Es lo único que se guarda de él."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()
