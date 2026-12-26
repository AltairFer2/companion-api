"""Utilidades de prueba compartidas por todos los módulos."""

import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import jwt
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.test import APIClient

from common import tenancy
from common.constants import ORIGIN_SYSTEM

API = "/api/v1"
GOOGLE_PROVIDER = "google.com"
BUSINESS_TYPE_STATIONERY = 1
UNIT_PIECE = 1
TAX_TYPE_VAT = 1
# El origen de la app en el navegador, el único permitido durante las pruebas.
APP_ORIGIN = "http://localhost:8081"
COOKIE_SESSION_HEADERS = {"X-Session-Transport": "cookie", "Origin": APP_ORIGIN}

# Lo mínimo para que cada formato se reconozca por su contenido.
PNG_IMAGE = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_IMAGE = b"\xff\xd8\xff\xe0" + b"\x00" * 32
WEBP_IMAGE = b"RIFF" + b"\x24\x00\x00\x00" + b"WEBP" + b"\x00" * 32


def firebase_token(
    email: str,
    *,
    uid: str | None = None,
    verified: bool = True,
    name: str = "Persona de Prueba",
    provider: str = GOOGLE_PROVIDER,
) -> str:
    """ID token como los que entrega el emulador de Firebase Auth: sin firma."""
    now = timezone.now()
    project = settings.FIREBASE_PROJECT_ID
    payload = {
        "iss": f"https://securetoken.google.com/{project}",
        "aud": project,
        "sub": uid or f"uid-{email}",
        "email": email,
        "email_verified": verified,
        "name": name,
        "iat": now,
        "exp": now + timedelta(hours=1),
        "firebase": {"sign_in_provider": provider},
    }
    return jwt.encode(payload, key=None, algorithm="none")  # type: ignore[arg-type]


@dataclass
class Actor:
    """Una persona con sesión iniciada en un negocio."""

    email: str
    summary: dict[str, Any]
    access_token: str
    refresh_token: str
    client: APIClient = field(default_factory=APIClient)

    @property
    def tenant_id(self) -> uuid.UUID:
        return uuid.UUID(str(self.summary["business"]["id"]))

    @property
    def user_id(self) -> uuid.UUID:
        return uuid.UUID(str(self.summary["user"]["id"]))

    @property
    def branch_id(self) -> uuid.UUID:
        return uuid.UUID(str(self.summary["branches"][0]["id"]))

    def use(self, grant: dict[str, Any]) -> None:
        """Adopta los tokens y el resumen de una respuesta de sesión."""
        self.summary = grant["summary"]
        self.access_token = grant["access_token"]
        self.refresh_token = grant["refresh_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.access_token}")

    def get(self, path: str, **params: Any) -> Response:
        return self.client.get(f"{API}{path}", params)

    def post(self, path: str, data: Any = None, **headers: str) -> Response:
        return self.client.post(f"{API}{path}", data or {}, format="json", headers=headers)

    def patch(self, path: str, data: Any) -> Response:
        return self.client.patch(f"{API}{path}", data, format="json")

    def put(self, path: str, data: Any) -> Response:
        return self.client.put(f"{API}{path}", data, format="json")

    def delete(self, path: str) -> Response:
        return self.client.delete(f"{API}{path}")


def upload_image(
    actor: Actor,
    content: bytes = PNG_IMAGE,
    *,
    name: str = "imagen.png",
    content_type: str = "image/png",
) -> Response:
    """Sube una imagen como lo hace la app: un formulario con el campo `file`."""
    upload = SimpleUploadedFile(name, content, content_type=content_type)
    return actor.client.post(f"{API}/files/", {"file": upload}, format="multipart")


def uploaded_image_url(actor: Actor) -> str:
    """Ruta de una imagen recién subida por esa persona."""
    response = upload_image(actor)
    assert response.status_code == 201, response.data
    return str(response.data["url"])


def import_file(
    actor: Actor,
    resource: str,
    content: bytes,
    *,
    name: str = "datos.csv",
    mapping: Mapping[str, str | None] | None = None,
    confirm: bool = False,
    overrides: Mapping[str, Mapping[str, str]] | None = None,
) -> Response:
    """Sube un archivo a `/<recurso>/import/` como lo hace la app."""
    body: dict[str, Any] = {
        "file": SimpleUploadedFile(name, content),
        "confirm": "true" if confirm else "false",
    }
    if mapping is not None:
        body["mapping"] = json.dumps(dict(mapping))
    if overrides is not None:
        body["overrides"] = json.dumps({row: dict(changes) for row, changes in overrides.items()})
    return actor.client.post(f"{API}/{resource}/import/", body, format="multipart")


def exchange(email: str, **body: Any) -> Response:
    """Llama a `/auth/exchange` con un token del emulador para ese correo."""
    token_options = {
        key: body.pop(key) for key in ("uid", "verified", "name", "provider") if key in body
    }
    payload = {"id_token": firebase_token(email, **token_options), **body}
    return APIClient().post(f"{API}/auth/exchange/", payload, format="json")


def login(email: str, **body: Any) -> Actor:
    """Inicia sesión y devuelve a la persona con su cliente ya autenticado."""
    response = exchange(email, **body)
    assert response.status_code == 200, response.data
    actor = Actor(email=email, summary={}, access_token="", refresh_token="")
    actor.use(response.data)
    return actor


def register_business(name: str, email: str | None = None) -> Actor:
    """Registra un negocio nuevo. Quien lo registra queda como propietario."""
    owner_email = email or f"propietario-{uuid.uuid4().hex[:8]}@example.com"
    return login(
        owner_email,
        business={"name": name, "business_type_id": BUSINESS_TYPE_STATIONERY},
    )


def invite(owner: Actor, email: str, role_name: str) -> Actor:
    """Invita a una persona con el rol indicado y le inicia sesión."""
    roles = owner.get("/roles/").data["results"]
    role_id = next(role["id"] for role in roles if role["name"] == role_name)
    response = owner.post("/invitations/", {"email": email, "role": role_id})
    assert response.status_code == 201, response.data
    return login(email, tenant_id=str(owner.tenant_id))


def attach_device(actor: Actor, owner: Actor, series: str = "A") -> dict[str, Any]:
    """Enrola un dispositivo y liga a él la sesión de `actor`."""
    device = owner.post(
        "/devices/",
        {
            "name": f"Caja {series}",
            "branch_id": str(owner.branch_id),
            "platform": "android",
            "series": series,
        },
    ).data
    grant = actor.post(
        "/auth/device/", {"device_id": device["id"], "device_credential": device["credential"]}
    )
    assert grant.status_code == 200, grant.data
    actor.use(grant.data)
    return dict(device)


def create_variant(
    owner: Actor, sku: str, price: str, *, taxed: bool = True, unit: int = UNIT_PIECE
) -> str:
    """Da de alta un producto con una sola variante, listo para venderse."""
    taxes = owner.get("/taxes/").data["results"]
    if taxed and not taxes:
        taxes = [
            owner.post(
                "/taxes/", {"name": "IVA 16 %", "tax_type_id": TAX_TYPE_VAT, "rate": "16"}
            ).data
        ]
    product = owner.post(
        "/products/",
        {
            "name": f"Producto {sku}",
            "unit_id": unit,
            "tax_ids": [taxes[0]["id"]] if taxed else [],
            "variants": [{"sku": sku, "price": price, "cost": "10"}],
        },
    )
    assert product.status_code == 201, product.data
    return str(product.data["variants"][0]["id"])


@contextmanager
def acting_as(
    tenant_id: uuid.UUID | None, user_id: uuid.UUID | None = None, *, origin: str = ORIGIN_SYSTEM
) -> Iterator[None]:
    """Opera directo en la base como si fuera ese negocio, sin pasar por la API."""
    context = tenancy.SessionContext(tenant_id=tenant_id, user_id=user_id, origin=origin)
    with tenancy.session(context):
        yield
