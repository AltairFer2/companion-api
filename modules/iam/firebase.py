"""Verificación del ID token de Firebase.

Firebase solo aporta la identidad: quién es la persona y si su correo está
verificado. La autorización vive en Mitsu, nunca en custom claims.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed

GOOGLE_PROVIDER = "google.com"
_CERTIFICATES_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
)
_KEY_CACHE_SECONDS = 3600
_REQUEST_TIMEOUT_SECONDS = 5
_CLOCK_SKEW_SECONDS = 30


@dataclass(frozen=True)
class FirebaseIdentity:
    uid: str
    email: str
    email_verified: bool
    name: str
    provider: str


@lru_cache(maxsize=1)
def _signing_keys() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        _CERTIFICATES_URL,
        cache_keys=True,
        lifespan=_KEY_CACHE_SECONDS,
        timeout=_REQUEST_TIMEOUT_SECONDS,
    )


def _issuer() -> str:
    return f"https://securetoken.google.com/{settings.FIREBASE_PROJECT_ID}"


def _decode_signed(token: str) -> dict[str, Any]:
    signing_key = _signing_keys().get_signing_key_from_jwt(token)
    claims: dict[str, Any] = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=settings.FIREBASE_PROJECT_ID,
        issuer=_issuer(),
        leeway=_CLOCK_SKEW_SECONDS,
        options={"require": ["exp", "iat", "sub", "aud", "iss"]},
    )
    return claims


def _decode_emulator(token: str) -> dict[str, Any]:
    """El emulador entrega tokens sin firma. Solo se aceptan en `dev`."""
    if settings.COMPANION_ENV != "dev":
        raise AuthenticationFailed("El emulador de Firebase solo se permite en dev.")
    claims: dict[str, Any] = jwt.decode(
        token,
        options={
            "verify_signature": False,
            "verify_exp": True,
            "verify_aud": True,
            "verify_iss": True,
        },
        audience=settings.FIREBASE_PROJECT_ID,
        issuer=_issuer(),
        leeway=_CLOCK_SKEW_SECONDS,
    )
    return claims


def verify_id_token(token: str) -> FirebaseIdentity:
    """Devuelve la identidad que respalda el token, o rechaza el acceso."""
    try:
        if settings.FIREBASE_AUTH_EMULATOR_HOST:
            claims = _decode_emulator(token)
        else:
            claims = _decode_signed(token)
    except (jwt.PyJWTError, ValueError) as error:
        raise AuthenticationFailed("El token de Firebase no es válido o ya venció.") from error

    uid = str(claims.get("sub") or "")
    email = str(claims.get("email") or "")
    if not uid or not email:
        raise AuthenticationFailed("El token de Firebase no trae la identidad completa.")
    firebase_claims = claims.get("firebase")
    provider = (
        firebase_claims.get("sign_in_provider", "") if isinstance(firebase_claims, dict) else ""
    )
    if provider != GOOGLE_PROVIDER:
        raise AuthenticationFailed("Solo se admite el inicio de sesión con Google.")
    return FirebaseIdentity(
        uid=uid,
        email=email,
        email_verified=bool(claims.get("email_verified", False)),
        name=str(claims.get("name") or email.split("@")[0]),
        provider=provider,
    )
