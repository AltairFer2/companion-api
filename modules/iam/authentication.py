"""Autenticación de cada petición con el token de acceso de Mitsu."""

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from common import tenancy
from common.auth import Principal
from common.constants import ORIGIN_API
from modules.iam import services, tokens

SCHEME = "Bearer"


class MitsuTokenAuthentication(BaseAuthentication):
    """Lee `Authorization: Bearer <token>` y fija el contexto de la transacción.

    El negocio, la persona y el dispositivo salen del token firmado por Mitsu,
    nunca de un dato que envíe el cliente. Aunque la petición sea anónima, la
    base recibe la dirección IP y el identificador de la petición.
    """

    def authenticate(self, request: Request) -> tuple[Principal, tokens.AccessClaims] | None:
        context = tenancy.SessionContext(
            ip_address=getattr(request, "client_ip", None),
            request_id=getattr(request, "request_id", None),
            origin=ORIGIN_API,
        )
        parts = get_authorization_header(request).split()
        if not parts or parts[0].decode("latin-1").lower() != SCHEME.lower():
            tenancy.activate(context)
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("El encabezado Authorization no tiene la forma esperada.")

        claims = tokens.read_access_token(parts[1].decode("latin-1"))
        tenancy.activate(
            tenancy.SessionContext(
                user_id=claims.user_id,
                tenant_id=claims.tenant_id,
                device_id=claims.device_id,
                ip_address=context.ip_address,
                request_id=context.request_id,
                origin=ORIGIN_API,
            )
        )
        return services.load_principal(claims), claims

    def authenticate_header(self, request: Request) -> str:
        return SCHEME
