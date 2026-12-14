"""Vistas del módulo `audit`."""

from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.request import Request
from rest_framework.response import Response

from common.permissions import HasModulePermission
from modules.audit import services
from modules.audit.permissions import MODULE_KEY
from modules.audit.serializers import LogPageSerializer, LogQuerySerializer


class AuditLogViewSet(viewsets.ViewSet):
    """Bitácora de cambios del negocio. Solo se consulta: nadie la modifica."""

    permission_classes = (HasModulePermission,)
    permission_module = MODULE_KEY
    permission_resource = "bitacora"

    @extend_schema(parameters=[LogQuerySerializer], responses=LogPageSerializer)
    def list(self, request: Request) -> Response:
        query = LogQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        data = dict(query.validated_data)
        page, page_size = data.pop("page"), data.pop("page_size")
        data["operation_id"] = data.pop("operation_type_id", None)
        count, entries = services.search(
            services.LogFilters(**data), page=page, page_size=page_size
        )
        return Response(LogPageSerializer({"count": count, "results": entries}).data)
