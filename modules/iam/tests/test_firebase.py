"""Verificación del ID token de Firebase con firma real (sin emulador)."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed

from common import testing
from modules.iam import firebase

PROJECT = "proyecto-de-prueba"
KEY_BITS = 2048


@pytest.fixture(scope="module")
def google_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=KEY_BITS)


@pytest.fixture(autouse=True)
def _signed_mode(
    settings: Any, monkeypatch: pytest.MonkeyPatch, google_key: rsa.RSAPrivateKey
) -> None:
    """Sin emulador, y con la llave pública de "Google" en lugar de pedirla por red."""
    settings.FIREBASE_AUTH_EMULATOR_HOST = ""
    settings.FIREBASE_PROJECT_ID = PROJECT
    client = SimpleNamespace(
        get_signing_key_from_jwt=lambda token: SimpleNamespace(key=google_key.public_key())
    )
    monkeypatch.setattr(firebase, "_signing_keys", lambda: client)


def _token(key: rsa.RSAPrivateKey, **overrides: Any) -> str:
    now = timezone.now()
    claims = {
        "iss": f"https://securetoken.google.com/{PROJECT}",
        "aud": PROJECT,
        "sub": "uid-123",
        "email": "ana@example.com",
        "email_verified": True,
        "name": "Ana",
        "iat": now,
        "exp": now + timedelta(hours=1),
        "firebase": {"sign_in_provider": "google.com"},
        **overrides,
    }
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "llave-1"})


def test_a_token_signed_by_google_is_accepted(google_key: rsa.RSAPrivateKey) -> None:
    identity = firebase.verify_id_token(_token(google_key))

    assert identity == firebase.FirebaseIdentity(
        uid="uid-123",
        email="ana@example.com",
        email_verified=True,
        name="Ana",
        provider="google.com",
    )


def test_a_token_signed_with_another_key_is_rejected() -> None:
    forged = _token(rsa.generate_private_key(public_exponent=65537, key_size=KEY_BITS))

    with pytest.raises(AuthenticationFailed):
        firebase.verify_id_token(forged)


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "otro-proyecto"},
        {"iss": "https://securetoken.google.com/otro-proyecto"},
        {"exp": timezone.now() - timedelta(hours=1)},
        {"sub": ""},
        {"email": ""},
        {"firebase": {"sign_in_provider": "password"}},
        {"firebase": "no-es-un-objeto"},
    ],
)
def test_tokens_with_wrong_claims_are_rejected(
    google_key: rsa.RSAPrivateKey, overrides: dict[str, Any]
) -> None:
    with pytest.raises(AuthenticationFailed):
        firebase.verify_id_token(_token(google_key, **overrides))


def test_an_unsigned_token_is_rejected_outside_the_emulator() -> None:
    with pytest.raises(AuthenticationFailed):
        firebase.verify_id_token(testing.firebase_token("ana@example.com"))


def test_the_emulator_is_refused_outside_dev(settings: Any) -> None:
    settings.FIREBASE_AUTH_EMULATOR_HOST = "localhost:9099"
    settings.COMPANION_ENV = "test"

    with pytest.raises(AuthenticationFailed):
        firebase.verify_id_token(testing.firebase_token("ana@example.com"))


def test_an_unverified_email_is_reported_as_such(google_key: rsa.RSAPrivateKey) -> None:
    identity = firebase.verify_id_token(_token(google_key, email_verified=False))

    assert identity.email_verified is False
