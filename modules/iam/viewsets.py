"""Vistas del módulo `iam`: sesión y administración de accesos."""

from dataclasses import replace
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from common.auth import Principal, principal_of
from common.permissions import (
    CREATE,
    HasModulePermission,
    IsAuthenticatedPrincipal,
    declared_permissions,
)
from common.viewsets import ResourceViewSet
from modules.iam import cookies, firebase, services
from modules.iam.models import Device, Invitation, Membership, Role
from modules.iam.permissions import MODULE_KEY
from modules.iam.serializers import (
    DeviceAttachSerializer,
    DeviceSerializer,
    ExchangeSerializer,
    InvitationSerializer,
    MemberSerializer,
    PermissionSerializer,
    PinLoginSerializer,
    PinSetSerializer,
    ProfileSerializer,
    RefreshSerializer,
    RoleSerializer,
    SessionGrantSerializer,
    SessionSummarySerializer,
    SwitchBusinessSerializer,
)

# `logout` comprueba por su cuenta quién cierra la sesión: el token de acceso o la cookie.
PUBLIC_ACTIONS = ("exchange", "refresh", "pin", "logout")


def _session_response(
    request: Request, grant: services.SessionGrant, *, via_cookie: bool
) -> Response:
    """La sesión recién abierta o renovada.

    Para la app del navegador el token de renovación va en una cookie que el
    código de la página no puede leer, y en el cuerpo viaja vacío. La cookie
    del dispositivo de ese negocio, si el navegador la presentó, se conserva.
    """
    if not via_cookie:
        return Response(SessionGrantSerializer(grant).data)
    response = Response(SessionGrantSerializer(replace(grant, refresh_token="")).data)
    cookies.set_refresh_token(response, grant.refresh_token)
    cookies.renew_device_credential(request, response, grant.summary["business"]["id"])
    return response


def _unauthorized(failure: AuthenticationFailed) -> Response:
    return Response(
        {"code": failure.default_code, "message": str(failure.detail)},
        status=status.HTTP_401_UNAUTHORIZED,
    )


class AuthViewSet(viewsets.ViewSet):
    """Sesión: intercambio del token de Firebase, renovación, PIN, perfil y cierre."""

    throttle_scope = "auth"

    def get_permissions(self) -> list[BasePermission]:
        if self.action in PUBLIC_ACTIONS:
            return [AllowAny()]
        return [IsAuthenticatedPrincipal()]

    @extend_schema(request=ExchangeSerializer, responses=SessionGrantSerializer)
    @action(detail=False, methods=["post"])
    def exchange(self, request: Request) -> Response:
        """Cambia el ID token de Firebase por una sesión de Mitsu."""
        via_cookie = cookies.uses_cookie(request)
        serializer = ExchangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        business = data.get("business")
        grant = services.exchange(
            firebase.verify_id_token(data["id_token"]),
            tenant_id=data.get("tenant_id"),
            registration=services.BusinessRegistration(**business) if business else None,
            device_id=data.get("device_id"),
            device_credential=data["device_credential"],
            browser_devices=cookies.device_credentials(request),
        )
        return _session_response(request, grant, via_cookie=via_cookie)

    @extend_schema(request=RefreshSerializer, responses=SessionGrantSerializer)
    @action(detail=False, methods=["post"])
    def refresh(self, request: Request) -> Response:
        """Renueva la sesión con el token de renovación, del cuerpo o de la cookie."""
        if cookies.uses_cookie(request):
            return self._refresh_from_cookie(request)
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refresh_token = serializer.validated_data["refresh_token"]
        if not refresh_token:
            raise serializers.ValidationError({"refresh_token": ["Este campo es requerido."]})
        return _session_response(request, services.refresh(refresh_token), via_cookie=False)

    def _refresh_from_cookie(self, request: Request) -> Response:
        try:
            grant = services.refresh(
                cookies.read_refresh_token(request), cookies.device_credentials(request)
            )
        except AuthenticationFailed as failure:
            # Se responde sin lanzar el error para poder retirar la cookie que ya no sirve.
            response = _unauthorized(failure)
            cookies.clear_refresh_token(response)
            return response
        return _session_response(request, grant, via_cookie=True)

    @extend_schema(request=PinLoginSerializer, responses=SessionGrantSerializer)
    @action(detail=False, methods=["post"])
    def pin(self, request: Request) -> Response:
        """Entrada de un cajero con su PIN, en un dispositivo ya enrolado."""
        via_cookie = cookies.uses_cookie(request)
        serializer = PinLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grant = services.pin_login(**serializer.validated_data)
        if grant is None:
            # Se responde sin lanzar un error para que el intento fallido quede guardado.
            return _unauthorized(AuthenticationFailed("PIN incorrecto o bloqueado."))
        return _session_response(request, grant, via_cookie=via_cookie)

    @extend_schema(methods=["get"], request=None, responses=SessionSummarySerializer)
    @extend_schema(methods=["patch"], request=ProfileSerializer, responses=SessionSummarySerializer)
    @action(detail=False, methods=["get", "patch"])
    def me(self, request: Request) -> Response:
        """Resumen vigente de la sesión, con sus permisos. Con PATCH cambia el perfil."""
        principal = principal_of(request)
        if request.method != "PATCH":
            return Response(SessionSummarySerializer(services.summarize(principal)).data)
        serializer = ProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        summary = services.update_profile(principal, serializer.validated_data)
        return Response(SessionSummarySerializer(summary).data)

    @extend_schema(request=DeviceAttachSerializer, responses=SessionGrantSerializer)
    @action(detail=False, methods=["post"])
    def device(self, request: Request) -> Response:
        """Liga la sesión a un dispositivo enrolado."""
        via_cookie = cookies.uses_cookie(request)
        serializer = DeviceAttachSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grant = services.attach_device(
            principal_of(request),
            serializer.validated_data["device_id"],
            serializer.validated_data["device_credential"],
        )
        return _session_response(request, grant, via_cookie=via_cookie)

    @extend_schema(request=SwitchBusinessSerializer, responses=SessionGrantSerializer)
    @action(detail=False, methods=["post"])
    def switch(self, request: Request) -> Response:
        """Pasa la sesión a otro negocio de la persona o a uno que registra."""
        serializer = SwitchBusinessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        business = serializer.validated_data.get("business")
        grant = services.switch_business(
            principal_of(request),
            tenant_id=serializer.validated_data.get("tenant_id"),
            registration=services.BusinessRegistration(**business) if business else None,
            browser_devices=cookies.device_credentials(request),
        )
        return _session_response(request, grant, via_cookie=cookies.uses_cookie(request))

    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=["post"])
    def logout(self, request: Request) -> Response:
        """Cierra la sesión del token de acceso o, en el navegador, la de la cookie.

        La cookie del dispositivo se queda: el navegador sigue enrolado para quien entre después.
        """
        via_cookie = cookies.uses_cookie(request)
        if isinstance(request.user, Principal):
            services.logout(request.user)
        elif via_cookie:
            services.logout_with_refresh_token(cookies.read_refresh_token(request))
        else:
            raise NotAuthenticated()
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if via_cookie:
            cookies.clear_refresh_token(response)
        return response


class RoleViewSet(ResourceViewSet[Role]):
    queryset = Role.all_objects.all()
    serializer_class = RoleSerializer
    service_class = services.RoleService
    permission_module = MODULE_KEY
    permission_resource = "rol"
    search_fields = ("name",)
    ordering_fields = ("name",)


class MemberViewSet(ResourceViewSet[Membership]):
    """Personas del negocio. Se dan de alta por invitación; inactivar es revocar."""

    queryset = Membership.all_objects.select_related("user", "role").prefetch_related("branches")
    serializer_class = MemberSerializer
    service_class = services.MemberService
    permission_module = MODULE_KEY
    permission_resource = "usuario"
    http_method_names = ("get", "put", "patch", "delete", "post", "head", "options")
    filterset_fields = ("role",)
    ordering_fields = ("joined_at",)

    def get_queryset(self) -> Any:
        # La base deja ver a cada quien sus pertenencias en otros negocios.
        return super().get_queryset().filter(tenant_id=principal_of(self.request).tenant_id)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(
            {"code": "usa_una_invitacion", "message": "Para dar de alta a alguien, invítalo."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class InvitationViewSet(ResourceViewSet[Invitation]):
    queryset = Invitation.all_objects.select_related("role").filter(accepted_at__isnull=True)
    serializer_class = InvitationSerializer
    service_class = services.InvitationService
    permission_module = MODULE_KEY
    permission_resource = "usuario"
    http_method_names = ("get", "post", "delete", "head", "options")


class DeviceViewSet(ResourceViewSet[Device]):
    queryset = Device.all_objects.all()
    serializer_class = DeviceSerializer
    service_class = services.DeviceService
    permission_module = MODULE_KEY
    permission_resource = "dispositivo"
    filterset_fields = ("branch_id",)
    search_fields = ("name", "series")
    ordering_fields = ("name",)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Enrola un dispositivo. Si lo pide la app del navegador, ese navegador es
        el dispositivo: su credencial queda en una cookie y en el cuerpo viaja vacía."""
        via_cookie = cookies.uses_cookie(request)
        response = super().create(request, *args, **kwargs)
        credential = response.data.get("credential")
        if via_cookie and credential:
            cookies.set_device_credential(response, principal_of(request).tenant_id, credential)
            response.data["credential"] = ""
        return response


class PinViewSet(viewsets.ViewSet):
    """Alta o cambio del PIN de un cajero en un dispositivo."""

    permission_classes = (HasModulePermission,)
    permission_module = MODULE_KEY
    permission_resource = "usuario"
    permission_actions = {"create": CREATE}

    @extend_schema(request=PinSetSerializer, responses={204: None})
    def create(self, request: Request) -> Response:
        serializer = PinSetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_pin(**serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PermissionViewSet(viewsets.ViewSet):
    """Todos los permisos que existen, para armar un rol."""

    permission_classes = (HasModulePermission,)
    permission_module = MODULE_KEY
    permission_resource = "rol"

    @extend_schema(responses=PermissionSerializer(many=True))
    def list(self, request: Request) -> Response:
        permissions = sorted(declared_permissions(), key=lambda permission: permission.key)
        return Response(PermissionSerializer(permissions, many=True).data)
