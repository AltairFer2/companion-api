"""Reconocimiento y resguardo en disco de las imágenes que sube un negocio.

El tipo de una imagen se decide por sus primeros bytes, nunca por el nombre ni
por el tipo que declara quien la envía. La ruta en disco se arma solo con
identificadores que genera el servidor.
"""

import re
import uuid
from collections.abc import Iterable
from pathlib import Path

from django.conf import settings

MEDIA_URL_PREFIX = "/api/v1/media/"

# Bytes que bastan para reconocer cualquiera de los formatos aceptados.
HEADER_BYTES = 12

PNG = "png"
JPEG = "jpeg"
WEBP = "webp"

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_RIFF_SIGNATURE = b"RIFF"
_WEBP_SIGNATURE = b"WEBP"
_WEBP_SIGNATURE_OFFSET = 8

_UUID_PATTERN = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_EXTENSION_PATTERN = "[a-z0-9]{1,5}"
# Termina en `$`: Django exige que la ruta completa coincida.
MEDIA_ROUTE = (
    rf"api/v1/media/(?P<tenant_id>{_UUID_PATTERN})/"
    rf"(?P<file_id>{_UUID_PATTERN})\.(?P<extension>{_EXTENSION_PATTERN})$"
)
_MEDIA_URL = re.compile(
    rf"^{re.escape(MEDIA_URL_PREFIX)}(?P<tenant_id>{_UUID_PATTERN})/"
    rf"(?P<file_id>{_UUID_PATTERN})\.(?P<extension>{_EXTENSION_PATTERN})$"
)


def detect_format(header: bytes) -> str | None:
    """Clave del formato en `cat_tipo_archivo`, o `None` si no es una imagen aceptada."""
    if header.startswith(_PNG_SIGNATURE):
        return PNG
    if header.startswith(_JPEG_SIGNATURE):
        return JPEG
    is_riff = header.startswith(_RIFF_SIGNATURE)
    if is_riff and header[_WEBP_SIGNATURE_OFFSET:HEADER_BYTES] == _WEBP_SIGNATURE:
        return WEBP
    return None


def media_url(tenant_id: uuid.UUID, file_id: uuid.UUID, extension: str) -> str:
    """Ruta pública de la imagen, relativa a la API."""
    return f"{MEDIA_URL_PREFIX}{tenant_id}/{file_id}.{extension}"


def parse_media_url(url: str) -> tuple[uuid.UUID, uuid.UUID, str] | None:
    """Negocio, archivo y extensión de una ruta de imagen, o `None` si no lo es."""
    match = _MEDIA_URL.fullmatch(url)
    if match is None:
        return None
    return uuid.UUID(match["tenant_id"]), uuid.UUID(match["file_id"]), match["extension"]


def disk_path(tenant_id: uuid.UUID, file_id: uuid.UUID, extension: str) -> Path:
    root: Path = settings.MEDIA_ROOT
    return root / str(tenant_id) / f"{file_id}.{extension}"


def write(path: Path, chunks: Iterable[bytes]) -> None:
    """Guarda la imagen. Nunca reemplaza un archivo que ya existe."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as target:
        for chunk in chunks:
            target.write(chunk)
