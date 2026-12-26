"""Quién opera en cada transacción y a qué negocio pertenece.

La API le dice a la base quién está operando con variables de sesión
(`app.id_usuario`, `app.id_negocio`...). Los disparadores de auditoría y de
bitácora y el aislamiento entre negocios (Row-Level Security) las leen.

El negocio sale siempre del token, nunca de un dato que envíe el cliente.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace

from django.db import connection

from common.constants import ORIGIN_SYSTEM


class NoTenantError(RuntimeError):
    """Se intentó operar una tabla de negocio sin haber fijado el negocio."""


@dataclass(frozen=True)
class SessionContext:
    user_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    ip_address: str | None = None
    request_id: uuid.UUID | None = None
    origin: str = ORIGIN_SYSTEM


_EMPTY = SessionContext()
_current: ContextVar[SessionContext] = ContextVar("session_context", default=_EMPTY)

_SET_VARIABLES_SQL = """
    SELECT set_config('app.id_usuario', %s, true),
           set_config('app.id_negocio', %s, true),
           set_config('app.id_dispositivo', %s, true),
           set_config('app.direccion_ip', %s, true),
           set_config('app.id_peticion', %s, true),
           set_config('app.origen', %s, true)
"""


def _as_text(value: object | None) -> str:
    return "" if value is None else str(value)


def activate(context: SessionContext) -> None:
    """Fija el contexto para lo que resta de la transacción actual.

    Las variables son locales a la transacción: al terminar, la base las
    olvida. Por eso exige estar dentro de una.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("El contexto de sesión solo se fija dentro de una transacción.")
    with connection.cursor() as cursor:
        cursor.execute(
            _SET_VARIABLES_SQL,
            [
                _as_text(context.user_id),
                _as_text(context.tenant_id),
                _as_text(context.device_id),
                _as_text(context.ip_address),
                _as_text(context.request_id),
                context.origin,
            ],
        )
    _current.set(context)


def all_tenant_ids() -> list[uuid.UUID]:
    """Todos los negocios, activos o no. Para las tareas de la plataforma."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT id_negocio_pk FROM sis.sis_negocio")
        return [row[0] for row in cursor.fetchall()]


def clear() -> None:
    """Olvida el contexto del lado de Python. La base ya olvidó el suyo."""
    _current.set(_EMPTY)


def current() -> SessionContext:
    return _current.get()


def current_tenant_id() -> uuid.UUID:
    tenant_id = _current.get().tenant_id
    if tenant_id is None:
        raise NoTenantError("No hay un negocio fijado en esta transacción.")
    return tenant_id


@contextmanager
def session(context: SessionContext) -> Iterator[SessionContext]:
    """Opera con `context` y al salir restaura el contexto anterior."""
    previous = _current.get()
    activate(context)
    try:
        yield context
    finally:
        if connection.in_atomic_block and not connection.needs_rollback:
            activate(previous)
        else:
            # La transacción falló o terminó: la base ya descartó las variables.
            _current.set(previous)


@contextmanager
def as_tenant(tenant_id: uuid.UUID, *, origin: str | None = None) -> Iterator[SessionContext]:
    """Cambia de negocio conservando el resto del contexto. Para tareas de sistema."""
    base = _current.get()
    context = replace(base, tenant_id=tenant_id, origin=origin or base.origin)
    with session(context) as active:
        yield active
