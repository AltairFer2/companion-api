"""API pública del módulo `org`: negocios, sucursales, propiedades e imágenes."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from rest_framework import status

from common import catalogs, tenancy
from common.constants import CURRENCY_MXN, TIME_ZONE_MEXICO_CITY
from common.errors import DomainError, NotFoundError
from common.services import BaseService
from modules.org import images
from modules.org.models import (
    FILE_NAME_MAX_LENGTH,
    Branch,
    Business,
    BusinessProperty,
    StoredFile,
    SystemProperty,
)

DEFAULT_BRANCH_NAME = "Matriz"
DEFAULT_BRANCH_CODE = "matriz"

TRUE_VALUE = "si"
FALSE_VALUE = "no"

# cat_tipo_dato
DATA_TYPE_INTEGER = 2
DATA_TYPE_DECIMAL = 3
DATA_TYPE_BOOLEAN = 4


class InvalidPropertyValueError(DomainError):
    default_code = "valor_de_propiedad_invalido"
    default_detail = "El valor no corresponde al tipo de la propiedad."


class PropertyNotConfigurableError(DomainError):
    default_code = "propiedad_no_configurable"
    default_detail = "Esa propiedad es de la plataforma y un negocio no puede cambiarla."


class UnsupportedImageError(DomainError):
    default_code = "imagen_no_admitida"
    default_detail = "Solo se aceptan imágenes PNG, JPEG o WebP."


class ImageTooLargeError(DomainError):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_code = "imagen_demasiado_grande"
    default_detail = "La imagen pesa más de lo permitido."


class UnknownImageError(DomainError):
    default_code = "imagen_desconocida"
    default_detail = "Esa imagen no es de tu negocio. Súbela de nuevo."


@dataclass(frozen=True)
class EffectiveProperty:
    key: str
    name: str
    description: str | None
    data_type_id: int
    value: str
    is_default: bool


class BusinessService(BaseService[Business]):
    model = Business

    @transaction.atomic
    def update(
        self,
        instance: Business,
        changes: Mapping[str, Any],
        *,
        expected_version: int | None = None,
    ) -> Business:
        if "logo_url" in changes:
            ensure_image_url(changes["logo_url"], current=instance.logo_url)
        return super().update(instance, changes, expected_version=expected_version)


class BranchService(BaseService[Branch]):
    model = Branch


@transaction.atomic
def create_business(
    *,
    name: str,
    business_type_id: int,
    time_zone_id: int = TIME_ZONE_MEXICO_CITY,
    currency_id: int = CURRENCY_MXN,
) -> tuple[Business, Branch]:
    """Da de alta un negocio con su primera sucursal.

    A partir de aquí la transacción opera dentro del negocio nuevo: quien llama
    termina de armarlo (roles, propietario) en ese contexto.
    """
    business: Business = Business.objects.create(
        name=name,
        business_type_id=business_type_id,
        time_zone_id=time_zone_id,
        currency_id=currency_id,
    )
    context = tenancy.current()
    tenancy.activate(
        tenancy.SessionContext(
            user_id=context.user_id,
            tenant_id=business.id,
            device_id=context.device_id,
            ip_address=context.ip_address,
            request_id=context.request_id,
            origin=context.origin,
        )
    )
    branch: Branch = Branch.objects.create(
        name=DEFAULT_BRANCH_NAME, code=DEFAULT_BRANCH_CODE, time_zone_id=time_zone_id
    )
    return business, branch


def get_business(business_id: uuid.UUID) -> Business:
    business: Business | None = Business.objects.filter(pk=business_id).first()
    if business is None:
        raise NotFoundError()
    return business


def business_names(business_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Nombre de cada negocio activo de la lista."""
    return dict(Business.objects.filter(pk__in=business_ids).values_list("id", "name"))


def all_business_ids() -> list[uuid.UUID]:
    """Todos los negocios, activos o no. Para las tareas de la plataforma."""
    return list(Business.all_objects.values_list("id", flat=True))


def branch_ids() -> list[uuid.UUID]:
    """Sucursales activas del negocio de la transacción."""
    return list(Branch.objects.values_list("id", flat=True))


def branch_names(ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(Branch.all_objects.filter(pk__in=ids).values_list("id", "name"))


def ensure_branch(branch_id: uuid.UUID) -> None:
    """Comprueba que la sucursal sea del negocio de la transacción y esté activa."""
    if not Branch.objects.filter(pk=branch_id).exists():
        raise NotFoundError("La sucursal no existe.")


# --- Imágenes -------------------------------------------------------------------


def _file_types() -> dict[int, dict[str, Any]]:
    return catalogs.by_id(catalogs.FILE_TYPES)


def max_image_bytes() -> int:
    limit: int = settings.MAX_IMAGE_BYTES
    return limit


def image_url(stored: StoredFile) -> str:
    """Ruta pública de una imagen guardada, relativa a la API."""
    extension = _file_types()[stored.file_type_id]["extension"]
    return images.media_url(stored.tenant_id, stored.id, extension)


def image_content_type(stored: StoredFile) -> str:
    return str(_file_types()[stored.file_type_id]["content_type"])


@transaction.atomic
def store_image(upload: UploadedFile) -> StoredFile:
    """Guarda una imagen del negocio de la transacción.

    El formato se reconoce por el contenido. Lo que no sea PNG, JPEG o WebP se
    rechaza, igual que lo que pese más del límite.
    """
    size = upload.size or 0
    if size > max_image_bytes():
        raise ImageTooLargeError()
    upload.seek(0)
    key = images.detect_format(upload.read(images.HEADER_BYTES))
    file_type = next((row for row in _file_types().values() if row["key"] == key), None)
    if file_type is None:
        raise UnsupportedImageError()
    stored: StoredFile = StoredFile.objects.create(
        file_type_id=file_type["id"],
        original_name=(upload.name or "")[:FILE_NAME_MAX_LENGTH],
        size=size,
    )
    upload.seek(0)
    images.write(
        images.disk_path(stored.tenant_id, stored.id, file_type["extension"]), upload.chunks()
    )
    return stored


def ensure_image_url(url: str | None, *, current: str | None = None) -> None:
    """Comprueba que la ruta sea de una imagen que subió el negocio de la transacción.

    Así nadie guarda una dirección externa ni la imagen de otro negocio. El
    valor que ya estaba guardado se acepta sin revisar de nuevo.
    """
    if url is None or url == current:
        return
    parsed = images.parse_media_url(url)
    if parsed is None:
        raise UnknownImageError()
    tenant_id, file_id, extension = parsed
    stored: StoredFile | None = StoredFile.objects.filter(pk=file_id).first()
    if (
        stored is None
        or tenant_id != tenancy.current_tenant_id()
        or extension != _file_types()[stored.file_type_id]["extension"]
    ):
        raise UnknownImageError()


# --- Propiedades ---------------------------------------------------------------


def _definition(key: str) -> SystemProperty:
    definition: SystemProperty | None = SystemProperty.objects.filter(key=key).first()
    if definition is None:
        raise NotFoundError("La propiedad no existe.")
    return definition


def property_value(key: str) -> str:
    """Valor vigente de una propiedad para el negocio de la transacción."""
    definition = _definition(key)
    if definition.per_business and tenancy.current().tenant_id is not None:
        override: BusinessProperty | None = BusinessProperty.objects.filter(
            system_property=definition
        ).first()
        if override is not None:
            return str(override.value)
    return str(definition.default_value)


def property_bool(key: str) -> bool:
    return property_value(key) == TRUE_VALUE


def property_int(key: str) -> int:
    return int(property_value(key))


def effective_properties() -> list[EffectiveProperty]:
    """Las propiedades que un negocio puede ajustar, con su valor vigente."""
    overrides = {
        override.system_property_id: override.value for override in BusinessProperty.objects.all()
    }
    return [
        EffectiveProperty(
            key=definition.key,
            name=definition.name,
            description=definition.description,
            data_type_id=definition.data_type_id,
            value=overrides.get(definition.id, definition.default_value),
            is_default=definition.id not in overrides,
        )
        for definition in SystemProperty.objects.filter(per_business=True)
    ]


def _validate_property_value(definition: SystemProperty, value: str) -> None:
    valid = True
    if definition.data_type_id == DATA_TYPE_BOOLEAN:
        valid = value in (TRUE_VALUE, FALSE_VALUE)
    elif definition.data_type_id == DATA_TYPE_INTEGER:
        valid = value.isdigit()
    elif definition.data_type_id == DATA_TYPE_DECIMAL:
        valid = value.replace(".", "", 1).isdigit()
    if not valid:
        raise InvalidPropertyValueError()


@transaction.atomic
def set_property(key: str, value: str) -> EffectiveProperty:
    """Fija el valor de una propiedad para el negocio de la transacción."""
    definition = _definition(key)
    if not definition.per_business:
        raise PropertyNotConfigurableError()
    _validate_property_value(definition, value)
    override: BusinessProperty | None = BusinessProperty.all_objects.filter(
        system_property=definition
    ).first()
    if override is None:
        BusinessProperty.objects.create(system_property=definition, value=value)
    else:
        override.value = value
        override.status_id = 1
        override.save(update_fields=["value", "status_id"])
    return next(item for item in effective_properties() if item.key == key)
