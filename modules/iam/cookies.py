"""Sesión por cookie, para la app que corre en el navegador.

En el navegador el token de renovación no se le entrega al código de la
página: viaja en una cookie `HttpOnly`, que ese código no puede leer. La app lo
pide con el encabezado `X-Session-Transport: cookie`.

La cookie solo se lee cuando llega ese encabezado desde un origen permitido.
Una página ajena no puede enviarlo: el navegador le exige antes un permiso de
CORS que la API solo da a los orígenes configurados.
"""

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


def read_refresh_token(request: Request) -> str:
    token: str = request.COOKIES.get(settings.REFRESH_COOKIE_NAME, "")
    return token


def set_refresh_token(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.REFRESH_TOKEN_DAYS * SECONDS_PER_DAY,
        path=COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite=SAME_SITE,
    )


def clear_refresh_token(response: Response) -> None:
    # Se vence con los mismos atributos con los que se creó, o el navegador la conserva.
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        "",
        max_age=0,
        path=COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite=SAME_SITE,
    )
