"""API pública del módulo `audit`: consulta de la bitácora.

La base guarda un registro del antes y otro del después de cada cambio, unidos
por `id_operacion`. Aquí se entregan juntos, como un solo cambio.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import connection

from common.constants import AUDIT_MOMENT_AFTER, AUDIT_MOMENT_BEFORE
from modules.iam import services as iam

# Columnas que no dicen nada a quien consulta: datos cifrados y sus huellas.
_HIDDEN_SUFFIXES = ("_cifrado", "_huella")

_FILTERS_SQL = """
    (%(table)s::text IS NULL OR tabla = %(table)s)
    AND (%(record_id)s::text IS NULL OR id_registro = %(record_id)s)
    AND (%(user_id)s::uuid IS NULL OR creado_por = %(user_id)s)
    AND (%(operation_id)s::smallint IS NULL OR id_operacion_bitacora_fk = %(operation_id)s)
    AND (%(since)s::timestamptz IS NULL OR creado_en >= %(since)s)
    AND (%(until)s::timestamptz IS NULL OR creado_en < %(until)s)
"""

_COUNT_SQL = f"SELECT count(DISTINCT id_operacion) FROM aud.aud_bitacora WHERE {_FILTERS_SQL}"  # noqa: S608

# Los filtros son parámetros; el texto de la consulta es fijo. `id_operacion` es un
# UUIDv7, así que ordenar por él es ordenar del cambio más reciente al más antiguo.
_PAGE_SQL = f"""
    SELECT id_operacion,
           (array_agg(tabla))[1],
           (array_agg(id_registro))[1],
           (array_agg(id_operacion_bitacora_fk))[1],
           (array_agg(id_origen_operacion_fk))[1],
           (array_agg(creado_por))[1],
           (array_agg(id_dispositivo_fk))[1],
           (array_agg(host(direccion_ip)))[1],
           max(creado_en),
           (array_agg(valores) FILTER (WHERE id_momento_bitacora_fk = %(before)s))[1],
           (array_agg(valores) FILTER (WHERE id_momento_bitacora_fk = %(after)s))[1]
    FROM aud.aud_bitacora
    WHERE {_FILTERS_SQL}
    GROUP BY id_operacion
    ORDER BY id_operacion DESC
    LIMIT %(limit)s OFFSET %(offset)s
"""  # noqa: S608


@dataclass(frozen=True)
class LogFilters:
    table: str | None = None
    record_id: str | None = None
    user_id: uuid.UUID | None = None
    operation_id: int | None = None
    since: datetime | None = None
    until: datetime | None = None


def _values(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    values: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
    return {key: value for key, value in values.items() if not key.endswith(_HIDDEN_SUFFIXES)}


def search(filters: LogFilters, *, page: int, page_size: int) -> tuple[int, list[dict[str, Any]]]:
    """Cambios del negocio de la transacción, del más reciente al más antiguo."""
    params: dict[str, Any] = {
        "table": filters.table,
        "record_id": filters.record_id,
        "user_id": filters.user_id,
        "operation_id": filters.operation_id,
        "since": filters.since,
        "until": filters.until,
    }
    with connection.cursor() as cursor:
        cursor.execute(_COUNT_SQL, params)
        total = int(cursor.fetchone()[0])
        cursor.execute(
            _PAGE_SQL,
            {
                **params,
                "before": AUDIT_MOMENT_BEFORE,
                "after": AUDIT_MOMENT_AFTER,
                "limit": page_size,
                "offset": (page - 1) * page_size,
            },
        )
        rows = cursor.fetchall()
    names = iam.user_names(row[5] for row in rows)
    return total, [
        {
            "operation_id": row[0],
            "table": row[1],
            "record_id": row[2],
            "operation_type_id": row[3],
            "origin_id": row[4],
            "user_id": row[5],
            "user_name": names.get(row[5], ""),
            "device_id": row[6],
            "ip_address": row[7],
            "occurred_at": row[8],
            "before": _values(row[9]),
            "after": _values(row[10]),
        }
        for row in rows
    ]
