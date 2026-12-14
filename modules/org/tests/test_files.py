"""Imágenes del negocio: subida, validación y entrega."""

import uuid
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from common import testing
from common.permissions import ROLE_CASHIER
from common.testing import API, JPEG_IMAGE, PNG_IMAGE, WEBP_IMAGE, Actor

pytestmark = pytest.mark.django_db

SVG_WITH_SCRIPT = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
HTML_PAGE = b"<!doctype html><html><script>alert(1)</script></html>"
WINDOWS_PROGRAM = b"MZ\x90\x00" + b"\x00" * 32


def _stored_files() -> list[Path]:
    root: Path = settings.MEDIA_ROOT
    return [path for path in root.rglob("*") if path.is_file()]


def _download(url: str) -> tuple[Any, bytes]:
    response: Any = APIClient().get(url)
    content = b"".join(response.streaming_content) if response.status_code == 200 else b""
    response.close()
    return response, content


@pytest.mark.parametrize(
    ("content", "extension", "content_type"),
    [
        (PNG_IMAGE, "png", "image/png"),
        (JPEG_IMAGE, "jpg", "image/jpeg"),
        (WEBP_IMAGE, "webp", "image/webp"),
    ],
)
def test_an_image_is_stored_and_served(
    owner: Actor, content: bytes, extension: str, content_type: str
) -> None:
    response = testing.upload_image(owner, content, name="foto del producto")

    assert response.status_code == 201, response.data
    assert response.data["content_type"] == content_type
    assert response.data["size"] == len(content)
    url = response.data["url"]
    assert url == f"/api/v1/media/{owner.tenant_id}/{response.data['id']}.{extension}"

    # Cualquiera con la ruta la ve: una etiqueta de imagen no envía el token.
    served, body = _download(url)
    assert served.status_code == 200
    assert body == content
    assert served["Content-Type"] == content_type
    assert served["X-Content-Type-Options"] == "nosniff"
    assert "immutable" in served["Cache-Control"]
    assert "sandbox" in served["Content-Security-Policy"]


def test_the_format_is_decided_by_the_content_not_by_the_name(owner: Actor) -> None:
    response = testing.upload_image(
        owner, JPEG_IMAGE, name="en-realidad-es-jpeg.png", content_type="image/png"
    )

    assert response.status_code == 201
    assert response.data["content_type"] == "image/jpeg"
    assert response.data["url"].endswith(".jpg")


@pytest.mark.parametrize(
    ("content", "name", "content_type"),
    [
        (SVG_WITH_SCRIPT, "logotipo.svg", "image/svg+xml"),
        (HTML_PAGE, "pagina.png", "image/png"),
        (WINDOWS_PROGRAM, "programa.jpg", "image/jpeg"),
        (b"RIFF\x24\x00\x00\x00WAVE" + b"\x00" * 32, "sonido.webp", "image/webp"),
        (b"\x89PNG", "cortada.png", "image/png"),
    ],
)
def test_what_is_not_an_accepted_image_is_rejected(
    owner: Actor, content: bytes, name: str, content_type: str
) -> None:
    response = testing.upload_image(owner, content, name=name, content_type=content_type)

    assert response.status_code == 422
    assert response.data["code"] == "imagen_no_admitida"
    assert _stored_files() == []


def test_an_empty_file_is_rejected(owner: Actor) -> None:
    response = testing.upload_image(owner, b"")

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_a_request_without_the_file_is_rejected(owner: Actor) -> None:
    response = owner.client.post(f"{API}/files/", {"otro": "dato"}, format="multipart")

    assert response.status_code == 400
    assert "file" in response.data["fields"]


def test_only_a_form_with_a_file_is_accepted(owner: Actor) -> None:
    response = owner.post("/files/", {"file": "texto"})

    assert response.status_code == 415


def test_an_image_over_the_limit_is_rejected(owner: Actor, settings: Any) -> None:
    settings.MAX_IMAGE_BYTES = 64

    response = testing.upload_image(owner, PNG_IMAGE + b"\x00" * 64)

    assert response.status_code == 413
    assert response.data["code"] == "imagen_demasiado_grande"
    assert _stored_files() == []


def test_a_huge_request_is_rejected_before_reading_it(owner: Actor, settings: Any) -> None:
    settings.MAX_IMAGE_BYTES = 64
    upload = SimpleUploadedFile("enorme.png", PNG_IMAGE + b"\x00" * 200_000, "image/png")

    response = owner.client.post(f"{API}/files/", {"file": upload}, format="multipart")

    assert response.status_code == 413


def test_the_name_sent_by_the_client_never_decides_where_it_is_stored(owner: Actor) -> None:
    response = testing.upload_image(owner, name="../../../fuera/de/lugar.png")

    assert response.status_code == 201, response.data
    root: Path = settings.MEDIA_ROOT
    expected = root / str(owner.tenant_id) / f"{response.data['id']}.png"
    assert _stored_files() == [expected]


def test_uploading_needs_a_session() -> None:
    upload = SimpleUploadedFile("imagen.png", PNG_IMAGE, content_type="image/png")

    response = APIClient().post(f"{API}/files/", {"file": upload}, format="multipart")

    assert response.status_code == 401
    assert _stored_files() == []


def test_any_member_can_upload_an_image(owner: Actor) -> None:
    cashier = testing.invite(owner, "cajera@example.com", ROLE_CASHIER)

    assert testing.upload_image(cashier).status_code == 201


def test_each_business_keeps_its_images_apart(owner: Actor, other_owner: Actor) -> None:
    mine = testing.uploaded_image_url(owner)
    theirs = testing.uploaded_image_url(other_owner)

    assert f"/{owner.tenant_id}/" in mine
    assert f"/{other_owner.tenant_id}/" in theirs
    # La imagen de un negocio no existe bajo la carpeta del otro.
    swapped = mine.replace(str(owner.tenant_id), str(other_owner.tenant_id))
    assert _download(swapped)[0].status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        f"/api/v1/media/{uuid.uuid7()}/{uuid.uuid7()}.png",
        f"/api/v1/media/{uuid.uuid7()}/{uuid.uuid7()}.exe",
        "/api/v1/media/../../.env.dev",
        "/api/v1/media/..%2F..%2F.env.dev",
        f"/api/v1/media/{uuid.uuid7()}/..%2F..%2F.env.dev",
        "/api/v1/media/",
    ],
)
def test_asking_for_something_that_is_not_a_stored_image_finds_nothing(path: str) -> None:
    response, _ = _download(path)

    assert response.status_code == 404


def test_images_are_read_only(owner: Actor) -> None:
    url = testing.uploaded_image_url(owner)

    assert owner.client.post(url, {}, format="json").status_code == 405
    assert owner.client.delete(url).status_code == 405


# --- Lo que usa una imagen -----------------------------------------------------------


def test_the_business_edits_its_data_and_its_logo(owner: Actor) -> None:
    logo = testing.uploaded_image_url(owner)

    response = owner.patch(
        f"/businesses/{owner.tenant_id}/",
        {"phone": "+525512345678", "address": "Av. Juárez 10, Centro", "logo_url": logo},
    )

    assert response.status_code == 200, response.data
    assert response.data["phone"] == "+525512345678"
    assert response.data["address"] == "Av. Juárez 10, Centro"
    assert response.data["logo_url"] == logo
    assert owner.get("/auth/me/").data["business"]["logo_url"] == logo


def test_the_logo_must_be_an_image_of_the_business(owner: Actor, other_owner: Actor) -> None:
    foreign = testing.uploaded_image_url(other_owner)

    for url in (foreign, "https://sitio-ajeno.example/logo.png"):
        response = owner.patch(f"/businesses/{owner.tenant_id}/", {"logo_url": url})

        assert response.status_code == 422
        assert response.data["code"] == "imagen_desconocida"


def test_a_cashier_cannot_edit_the_business(owner: Actor) -> None:
    cashier = testing.invite(owner, "cajera@example.com", ROLE_CASHIER)

    response = cashier.patch(f"/businesses/{owner.tenant_id}/", {"phone": "5512345678"})

    assert response.status_code == 403


def test_the_catalogs_list_the_themes_and_the_image_formats(api: APIClient) -> None:
    catalogs = api.get(f"{API}/catalogs/").data

    assert [theme["key"] for theme in catalogs["themes"]] == ["oscuro", "claro"]
    assert {row["extension"]: row["content_type"] for row in catalogs["file_types"]} == {
        "png": "image/png",
        "jpg": "image/jpeg",
        "webp": "image/webp",
    }
