"""Vistas del módulo `org`."""

import uuid
from typing import Any

from django.db import transaction
from django.http import FileResponse, Http404, HttpRequest
from django.views.decorators.http import require_safe
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from common import catalogs
from common.auth import principal_of
from common.permissions import EDIT, HasModulePermission, IsAuthenticatedPrincipal
from common.viewsets import ResourceViewSet
from modules.org import images, services
from modules.org.models import Branch, Business
from modules.org.permissions import MODULE_KEY
from modules.org.serializers import (
    BranchSerializer,
    BusinessSerializer,
    FileUploadSerializer,
    PropertySerializer,
    StoredFileSerializer,
)

# Lo que puede medir de más una petición por los separadores del formulario.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
# Una imagen nunca cambia: su ruta lleva su identificador.
MEDIA_CACHE_CONTROL = "public, max-age=31536000, immutable"
MEDIA_CONTENT_SECURITY_POLICY = "default-src 'none'; sandbox"


class BusinessViewSet(ResourceViewSet[Business]):
    """El negocio de la sesión. Se da de alta al registrarse, no aquí."""

    queryset = Business.all_objects.all()
    serializer_class = BusinessSerializer
    service_class = services.BusinessService
    permission_module = MODULE_KEY
    permission_resource = "negocio"
    http_method_names = ("get", "put", "patch", "delete", "head", "options")

    def get_queryset(self) -> Any:
        # sis_negocio es una tabla global: aquí se limita al negocio del token.
        return super().get_queryset().filter(pk=principal_of(self.request).tenant_id)


class BranchViewSet(ResourceViewSet[Branch]):
    queryset = Branch.all_objects.all()
    serializer_class = BranchSerializer
    service_class = services.BranchService
    permission_module = MODULE_KEY
    permission_resource = "sucursal"
    search_fields = ("name", "code")
    ordering_fields = ("name", "code")


class PropertyViewSet(viewsets.ViewSet):
    """Propiedades configurables del negocio, con su valor vigente."""

    permission_classes = (HasModulePermission,)
    permission_module = MODULE_KEY
    permission_resource = "propiedad"
    permission_actions = {"update": EDIT}
    lookup_field = "key"
    lookup_value_regex = "[a-z_]+"

    @extend_schema(responses=PropertySerializer(many=True))
    def list(self, request: Request) -> Response:
        return Response(PropertySerializer(services.effective_properties(), many=True).data)

    @extend_schema(request=PropertySerializer, responses=PropertySerializer)
    def update(self, request: Request, key: str) -> Response:
        serializer = PropertySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.set_property(key, serializer.validated_data["value"])
        return Response(PropertySerializer(updated).data)


class FileViewSet(viewsets.ViewSet):
    """Imágenes del negocio: de un producto, el logotipo, una foto o una portada.

    Cualquier persona del negocio puede subir una. Lo que se recibe es la ruta
    que después se asigna al producto, al perfil o al negocio.
    """

    permission_classes = (IsAuthenticatedPrincipal,)
    parser_classes = (MultiPartParser,)
    throttle_scope = "files"

    @extend_schema(
        request={"multipart/form-data": FileUploadSerializer},
        responses={201: StoredFileSerializer},
    )
    def create(self, request: Request) -> Response:
        # Se revisa el tamaño declarado antes de leer el cuerpo de la petición.
        declared_bytes = int(request.META.get("CONTENT_LENGTH") or 0)
        if declared_bytes > services.max_image_bytes() + MULTIPART_OVERHEAD_BYTES:
            raise services.ImageTooLargeError()
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        stored = services.store_image(serializer.validated_data["file"])
        return Response(StoredFileSerializer(stored).data, status=status.HTTP_201_CREATED)


@require_safe
@transaction.non_atomic_requests
def serve_media(request: HttpRequest, tenant_id: str, file_id: str, extension: str) -> FileResponse:
    """Entrega una imagen. Es pública: su ruta no se puede adivinar.

    Una etiqueta de imagen no puede enviar el token de la sesión, así que la
    protección es la ruta, que lleva dos identificadores aleatorios. La ruta en
    disco se arma con los identificadores ya validados, nunca con texto libre.
    """
    content_types = {
        row["extension"]: row["content_type"] for row in catalogs.rows(catalogs.FILE_TYPES)
    }
    content_type = content_types.get(extension)
    path = images.disk_path(uuid.UUID(tenant_id), uuid.UUID(file_id), extension)
    if content_type is None or not path.is_file():
        raise Http404()
    response = FileResponse(path.open("rb"), content_type=content_type)
    response["Cache-Control"] = MEDIA_CACHE_CONTROL
    response["Content-Security-Policy"] = MEDIA_CONTENT_SECURITY_POLICY
    response["X-Content-Type-Options"] = "nosniff"
    return response
