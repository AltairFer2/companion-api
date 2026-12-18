"""Vistas del módulo `sync`: el token de PowerSync, su llave pública y la subida
de los cambios hechos sin conexión."""

from dataclasses import asdict

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from common.auth import principal_of
from common.permissions import IsAuthenticatedPrincipal
from modules.sync import serializers, services

# PowerSync descarga la llave pública sin sesión.
PUBLIC_ACTIONS = ("jwks",)


class SyncViewSet(viewsets.ViewSet):
    def get_permissions(self) -> list[BasePermission]:
        if self.action in PUBLIC_ACTIONS:
            return [AllowAny()]
        return [IsAuthenticatedPrincipal()]

    @extend_schema(request=None, responses=serializers.SyncTokenSerializer)
    @action(detail=False, methods=["post"])
    def token(self, request: Request) -> Response:
        """Token corto para conectarse a PowerSync. La app pide otro antes de que venza."""
        token = services.issue_token(principal_of(request))
        return Response(serializers.SyncTokenSerializer(asdict(token)).data)

    @extend_schema(request=None, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"], authentication_classes=())
    def jwks(self, request: Request) -> Response:
        """Llave pública con que PowerSync valida el token."""
        return Response(services.public_jwks())

    @extend_schema(
        request=serializers.UploadRequestSerializer,
        responses=serializers.UploadResponseSerializer,
    )
    @action(detail=False, methods=["post"])
    def upload(self, request: Request) -> Response:
        """Aplica los cambios hechos sin conexión, en orden, y dice qué pasó con cada uno."""
        body = serializers.UploadRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        operations = [services.Operation(**item) for item in body.validated_data["operations"]]
        results = services.apply_all(request, operations)
        return Response(serializers.UploadResponseSerializer({"results": results}).data)
