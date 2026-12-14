"""Errores de negocio y su forma única de respuesta.

Toda respuesta de error tiene la misma forma:

    {"code": "conflicto_version", "message": "...", "fields": {...}}

Nunca se devuelven trazas, consultas SQL ni detalles del servidor.
"""

import logging
from typing import Any

from django.db import IntegrityError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from common.models import DeletionNotAllowedError

logger = logging.getLogger(__name__)

UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"


class DomainError(APIException):
    """Una regla de negocio impide la operación."""

    status_code: int = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "regla_de_negocio"
    default_detail = "La operación no cumple una regla del negocio."

    def __init__(self, detail: str | None = None, *, data: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        # Datos que el cliente necesita para resolver el error. Nunca datos sensibles.
        self.data = data


class VersionConflictError(DomainError):
    """Otra persona cambió el registro antes: gana lo que ya está guardado."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflicto_version"
    default_detail = "El registro cambió desde que lo abriste. Vuelve a cargarlo."


class DuplicateError(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "duplicado"
    default_detail = "Ya existe un registro con esos datos."


class NotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "no_encontrado"
    default_detail = "El registro no existe."


def _error_response(
    code: str, message: str, http_status: int, fields: Any = None, data: Any = None
) -> Response:
    body: dict[str, Any] = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    if data:
        body["data"] = data
    return Response(body, status=http_status)


def _from_integrity_error(error: IntegrityError) -> Response | None:
    sqlstate = getattr(error.__cause__, "sqlstate", None)
    if sqlstate == UNIQUE_VIOLATION:
        return _error_response(
            DuplicateError.default_code,
            str(DuplicateError.default_detail),
            status.HTTP_409_CONFLICT,
        )
    if sqlstate == FOREIGN_KEY_VIOLATION:
        return _error_response(
            "referencia_invalida",
            "Uno de los registros relacionados no existe.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return None


def exception_handler(error: Exception, context: dict[str, Any]) -> Response | None:
    """Convierte cualquier error conocido en la respuesta única de la API."""
    # Se importa aquí porque rest_framework.views carga la autenticación del
    # proyecto al importarse, y esta depende de este módulo.
    from rest_framework.views import exception_handler as drf_exception_handler

    if isinstance(error, IntegrityError):
        return _from_integrity_error(error)
    if isinstance(error, DeletionNotAllowedError):
        return _error_response("no_se_borra", str(error), status.HTTP_405_METHOD_NOT_ALLOWED)

    response = drf_exception_handler(error, context)
    if response is None:
        return None
    if isinstance(error, ValidationError):
        return _error_response(
            "datos_invalidos", "Revisa los datos enviados.", response.status_code, response.data
        )
    if isinstance(error, APIException):
        detail = error.detail
        code = getattr(detail, "code", None) or error.default_code
        return _error_response(
            str(code), str(detail), response.status_code, data=getattr(error, "data", None)
        )
    return _error_response("error", str(response.data.get("detail", "")), response.status_code)
