"""Sesión por cookie, para la app que corre en el navegador.

En el navegador ni el token de renovación ni la credencial del dispositivo se
le entregan al código de la página: viajan en cookies `HttpOnly`, que ese
código no puede leer. La app lo pide con el encabezado
`X-Session-Transport: cookie`.

Las cookies solo se leen cuando llega ese encabezado desde un origen permitido.
Una página ajena no puede enviarlo: el navegador le exige antes un permiso de
CORS que la API solo da a los orígenes configurados.
"""

import uuid
from typing import Literal

from django.conf import settings
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from common.errors import DomainError

TRANSPORT_HEADER = "X-Session-Transport"
COOKIE_TRANSPORT = "cookie"
# El navegador solo envía la cookie a las rutas de sesión.
COOKIE_PATH = "/api/v1/auth/"
# El navegador no la manda en peticiones que nacen en otro sitio.
SAME_SITE: Literal["Strict"] = "Strict"
SECONDS_PER_DAY = 24 * 60 * 60


class OriginNotAllowedError(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "origen_no_permitido"
    default_detail = "La sesión por cookie solo se permite desde la app."


def uses_cookie(request: Request) -> bool:
    """Si la petición pide la sesión por cookie. Falla si no viene de la app."""
    if request.headers.get(TRANSPORT_HEADER, "").lower() != COOKIE_TRANSPORT:
        return False
    if request.headers.get("Origin", "") not in settings.CORS_ALLOWED_ORIGINS:
        raise OriginNotAllowedError()
    return True


def _set(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        path=COOKIE_PATH,
        secure=settings.AUTH_COOKIES_SECURE,
        httponly=True,
        samesite=SAME_SITE,
    )


def read_refresh_token(request: Request) -> str:
    token: str = request.COOKIES.get(settings.REFRESH_COOKIE_NAME, "")
    return token


def set_refresh_token(response: Response, refresh_token: str) -> None:
    _set(
        response,
        settings.REFRESH_COOKIE_NAME,
        refresh_token,
        settings.REFRESH_TOKEN_DAYS * SECONDS_PER_DAY,
    )


def clear_refresh_token(response: Response) -> None:
    # Se vence con los mismos atributos con los que se creó, o el navegador la conserva.
    _set(response, settings.REFRESH_COOKIE_NAME, "", 0)


# --- El navegador como dispositivo enrolado -------------------------------------


def device_credentials(request: Request) -> dict[str, str]:
    """La credencial de dispositivo que el navegador guarda de cada negocio, por
    el id del negocio. Vacío si la petición no pide la sesión por cookie."""
    if not uses_cookie(request):
        return {}
    prefix: str = settings.DEVICE_COOKIE_PREFIX
    return {
        name.removeprefix(prefix): credential
        for name, credential in request.COOKIES.items()
        if name.startswith(prefix)
    }


def set_device_credential(response: Response, tenant_id: uuid.UUID, credential: str) -> None:
    """Deja el navegador como dispositivo de ese negocio.

    Hay una cookie por negocio: quien trabaja en varios desde el mismo
    navegador conserva el dispositivo de cada uno al cambiar de negocio.
    """
    _set(
        response,
        f"{settings.DEVICE_COOKIE_PREFIX}{tenant_id}",
        credential,
        settings.DEVICE_COOKIE_DAYS * SECONDS_PER_DAY,
    )


def renew_device_credential(request: Request, response: Response, tenant_id: uuid.UUID) -> None:
    """Vuelve a poner la credencial que el navegador presentó de ese negocio, con
    su plazo entero: así no la pierde mientras siga usándose."""
    credential = device_credentials(request).get(str(tenant_id))
    if credential:
        set_device_credential(response, tenant_id, credential)
