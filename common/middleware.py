"""Middleware propio: CORS con lista de orígenes y datos de la petición."""

import uuid
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse

from common import tenancy

GetResponse = Callable[[HttpRequest], HttpResponse]

CORS_ALLOWED_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
CORS_ALLOWED_HEADERS = "Authorization, Content-Type, Idempotency-Key, X-Session-Transport"
CORS_MAX_AGE_SECONDS = "600"


class CorsMiddleware:
    """Permite llamar a la API solo desde los orígenes configurados.

    La app web corre en otro origen que la API. Cada petición se autentica con
    el encabezado Authorization; las únicas cookies son la del token de
    renovación y las del dispositivo enrolado, que el navegador solo envía a
    las rutas de sesión de un origen permitido.
    """

    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        origin = request.headers.get("Origin", "")
        allowed = origin in settings.CORS_ALLOWED_ORIGINS
        is_preflight = (
            request.method == "OPTIONS" and "Access-Control-Request-Method" in request.headers
        )
        response = HttpResponse(status=204) if is_preflight else self.get_response(request)
        response["Vary"] = "Origin"
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = CORS_ALLOWED_METHODS
            response["Access-Control-Allow-Headers"] = CORS_ALLOWED_HEADERS
            response["Access-Control-Allow-Credentials"] = "true"
            response["Access-Control-Max-Age"] = CORS_MAX_AGE_SECONDS
        return response


class RequestContextMiddleware:
    """Le pone a cada petición un identificador y su dirección IP.

    La autenticación los pasa a la base como variables de sesión, y de ahí
    llegan a la bitácora.
    """

    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request.request_id = uuid.uuid7()  # type: ignore[attr-defined]
        request.client_ip = request.META.get("REMOTE_ADDR") or None  # type: ignore[attr-defined]
        try:
            response = self.get_response(request)
        finally:
            # La base ya olvidó las variables de la transacción; Python también.
            tenancy.clear()
        response["X-Request-Id"] = str(request.request_id)  # type: ignore[attr-defined]
        return response
