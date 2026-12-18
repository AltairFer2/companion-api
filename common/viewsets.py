"""Viewset genérico de un recurso.

Los viewsets de los módulos solo declaran `queryset` (con `all_objects`), `serializer_class`,
`permission_module`, `permission_resource`, filtros, búsqueda y orden. Toda la
conducta vive aquí y las reglas de negocio en el servicio del recurso.
"""

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer as DrfBaseSerializer

from common import catalogs, idempotency, imports
from common.auth import principal_of
from common.constants import MULTIPART_OVERHEAD_BYTES, STATUS_ACTIVE
from common.models import BaseModel
from common.permissions import EDIT
from common.serializers import ImportReportSerializer, ImportRequestSerializer
from common.services import BaseService

INCLUDE_INACTIVE_PARAM = "include_inactive"

# Recursos que la app puede cambiar sin conexión, por el nombre de su tabla. Con
# ese nombre los guarda la app en su base local y los sube a `/sync/upload/`.
_SYNCABLE: dict[str, type[ResourceViewSet[Any]]] = {}


def syncable_viewset(table: str) -> type[ResourceViewSet[Any]] | None:
    """El viewset que aplica los cambios sin conexión de `table`, si los acepta."""
    return _SYNCABLE.get(table)


class ResourceViewSet[ModelT: BaseModel](viewsets.ModelViewSet[ModelT]):
    """CRUD con permisos por acción, paginación, filtros e idempotencia.

    - "Borrar" inactiva el registro; `reactivate` lo devuelve a activo.
    - Las listas muestran solo lo activo, salvo con `?include_inactive=true`.
    - Crear con el encabezado `Idempotency-Key` no duplica al reenviar.
    """

    permission_module: str
    permission_resource: str
    permission_actions: dict[str, str] = {}
    service_class: type[BaseService[Any]] | None = None
    # Un recurso que no se inactiva (una venta se cancela) tampoco publica `reactivate`.
    supports_inactivation: bool = True
    # Solo el recurso que declara cómo importarse publica `import`.
    importer: imports.Importer[Any] | None = None
    # Sin límite propio; la importación usa el de los archivos.
    throttle_scope: str | None = None
    # Nombres de los campos del serializador para los mensajes de error de la importación.
    import_labels: dict[str, str] = {}
    # La app puede cambiarlo sin conexión: sus cambios llegan por `/sync/upload/`
    # y pasan por este mismo viewset, con sus permisos, validaciones y servicio.
    syncable: bool = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.syncable:
            _SYNCABLE[cls.queryset.model._meta.db_table] = cls  # type: ignore[union-attr]

    @classmethod
    def get_extra_actions(cls) -> list[Any]:
        actions: list[Any] = super().get_extra_actions()
        hidden = set()
        if not cls.supports_inactivation:
            hidden.add("reactivate")
        if cls.importer is None:
            hidden.add("import_file")
        return [extra for extra in actions if extra.__name__ not in hidden]

    def get_service(self) -> BaseService[ModelT]:
        if self.service_class is not None:
            return self.service_class()
        return BaseService(self.get_model())

    def get_model(self) -> type[ModelT]:
        model: type[ModelT] = self.queryset.model  # type: ignore[union-attr]
        return model

    def get_queryset(self) -> QuerySet[ModelT]:
        """Solo lo activo, salvo al reactivar o al pedir `?include_inactive=true`.

        Por eso `queryset` se declara con `all_objects`: quien decide si lo
        inactivo se muestra es este viewset, no cada módulo.
        """
        queryset = super().get_queryset()
        wants_inactive = self.request.query_params.get(INCLUDE_INACTIVE_PARAM) == "true"
        shows_inactive = self.action == "reactivate" or (
            self.action in ("list", "retrieve") and wants_inactive
        )
        if not shows_inactive:
            queryset = queryset.filter(status_id=STATUS_ACTIVE)
        if not queryset.ordered:
            # Las llaves son UUIDv7: ordenar por ellas es ordenar por creación.
            queryset = queryset.order_by("pk")
        return queryset

    # --- Altas ---------------------------------------------------------------

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        key = request.headers.get(idempotency.HEADER, "")[: idempotency.MAX_KEY_LENGTH]
        resource = f"{self.permission_module}.{self.permission_resource}"
        body_hash = idempotency.request_hash(request.data) if key else ""
        if key:
            previous = idempotency.find(key, resource, body_hash)
            if previous is not None and previous.record_id is not None:
                instance = self.get_service().get(previous.record_id, include_inactive=True)
                return Response(self.get_serializer(instance).data, status=status.HTTP_200_OK)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        created = serializer.instance
        if key and created is not None:
            idempotency.record(key, resource, body_hash, record_id=created.pk)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer: DrfBaseSerializer[ModelT]) -> None:
        data = dict(serializer.validated_data)
        data.pop("version", None)
        serializer.instance = self.get_service().create(data)

    # --- Cambios -------------------------------------------------------------

    def perform_update(self, serializer: DrfBaseSerializer[ModelT]) -> None:
        changes = dict(serializer.validated_data)
        expected_version = changes.pop("version", None)
        instance = serializer.instance
        if instance is None:  # pragma: no cover - DRF siempre lo trae al actualizar
            raise RuntimeError("No hay registro que actualizar.")
        serializer.instance = self.get_service().update(
            instance, changes, expected_version=expected_version
        )

    # --- Inactivación en lugar de borrado -----------------------------------

    def perform_destroy(self, instance: ModelT) -> None:
        self.get_service().deactivate(instance)

    @action(detail=True, methods=["post"])
    def reactivate(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        instance = self.get_service().reactivate(self.get_object())
        return Response(self.get_serializer(instance).data)

    # --- Importación desde un archivo --------------------------------------

    @extend_schema(
        request={"multipart/form-data": ImportRequestSerializer},
        responses=ImportReportSerializer,
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        parser_classes=(MultiPartParser,),
        throttle_scope="files",
    )
    def import_file(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Trae registros de un .xlsx o .csv, por ejemplo exportado de otro sistema.

        Sin `confirm` solo revisa y reporta qué haría con cada fila; con
        `confirm` guarda las filas válidas y omite las que tienen error.
        """
        importer = self.importer
        if importer is None:  # pragma: no cover - la acción no se publica sin él
            raise PermissionDenied()
        declared_bytes = int(request.META.get("CONTENT_LENGTH") or 0)
        if declared_bytes > imports.MAX_IMPORT_BYTES + MULTIPART_OVERHEAD_BYTES:
            raise imports.ImportFileTooLargeError()
        body = ImportRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        table = imports.read_table(body.validated_data["file"])
        mapping = imports.resolve_mapping(
            table.columns, importer.fields, body.validated_data.get("mapping")
        )
        overrides = imports.check_overrides(importer.fields, body.validated_data.get("overrides"))
        report = imports.run(
            table,
            importer,
            mapping,
            self._save_imported,
            confirm=body.validated_data["confirm"],
            payload_labels=self.import_labels,
            overrides=overrides,
        )
        return Response(ImportReportSerializer(report).data)

    def _save_imported(self, payload: dict[str, Any], existing: ModelT | None) -> None:
        """Guarda una fila igual que el formulario: mismo serializador y mismo servicio."""
        if existing is not None and not principal_of(self.request).can(
            f"{self.permission_module}.{self.permission_resource}.{EDIT}"
        ):
            raise PermissionDenied("Ya existe y no tienes permiso para cambiarlo.")
        serializer = self.get_serializer(existing, data=payload, partial=existing is not None)
        serializer.is_valid(raise_exception=True)
        if existing is None:
            self.perform_create(serializer)
        else:
            self.perform_update(serializer)


class CatalogViewSet(viewsets.ViewSet):
    """Catálogos globales para llenar las listas de la app: tipos de negocio,
    unidades de medida, tipos de producto... Son públicos: no llevan datos de nadie."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def list(self, request: Request) -> Response:
        return Response(catalogs.everything())
