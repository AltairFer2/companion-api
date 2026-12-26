"""Catálogos globales del esquema `cat`, para llenar las listas de la app.

Son los mismos en todos los negocios y solo cambian con una migración, así que
se leen una vez por proceso. La API los entrega con nombres en inglés, como el
resto del contrato; en la base siguen en español.
"""

from dataclasses import dataclass, field
from functools import cache
from typing import Any

from django.db import connection
from psycopg import sql

from common.constants import STATUS_ACTIVE

BUSINESS_TYPES = "business_types"
CURRENCIES = "currencies"
TIME_ZONES = "time_zones"
PLATFORMS = "platforms"
PRODUCT_TYPES = "product_types"
UNITS = "units"
TAX_TYPES = "tax_types"
AUDIT_OPERATIONS = "audit_operations"
PAYMENT_TYPES = "payment_types"
SALE_STATES = "sale_states"
THEMES = "themes"
FILE_TYPES = "file_types"
SUGGESTED_CATEGORIES = "suggested_categories"
SUGGESTED_BRANDS = "suggested_brands"
SUGGESTED_PRESENTATIONS = "suggested_presentations"
CREDIT_STATES = "credit_states"
CREDIT_TERM_TYPES = "credit_term_types"
PAYMENT_FREQUENCIES = "payment_frequencies"
DELIVERY_STATES = "delivery_states"
DELIVERY_OMISSION_REASONS = "delivery_omission_reasons"


@dataclass(frozen=True)
class Catalog:
    """Una tabla de `cat`. `extras` son sus columnas propias: nombre en la API -> columna."""

    table: str
    extras: dict[str, str] = field(default_factory=dict)


CATALOGS: dict[str, Catalog] = {
    BUSINESS_TYPES: Catalog("tipo_negocio", {"service_words": "palabras_servicio"}),
    CURRENCIES: Catalog("moneda", {"symbol": "simbolo", "decimals": "decimales"}),
    TIME_ZONES: Catalog("zona_horaria"),
    PLATFORMS: Catalog("plataforma"),
    PRODUCT_TYPES: Catalog("tipo_producto"),
    UNITS: Catalog(
        "unidad_medida", {"abbreviation": "abreviatura", "allows_decimals": "permite_decimales"}
    ),
    TAX_TYPES: Catalog("tipo_impuesto"),
    AUDIT_OPERATIONS: Catalog("operacion_bitacora"),
    PAYMENT_TYPES: Catalog("tipo_metodo_pago"),
    SALE_STATES: Catalog("estado_venta"),
    THEMES: Catalog("tema"),
    FILE_TYPES: Catalog(
        "tipo_archivo", {"extension": "extension", "content_type": "tipo_contenido"}
    ),
    SUGGESTED_CATEGORIES: Catalog(
        "categoria_sugerida",
        {
            "business_type_id": "id_tipo_negocio_fk",
            "sort_order": "orden",
            "keywords": "palabras_clave",
        },
    ),
    SUGGESTED_BRANDS: Catalog("marca_sugerida", {"business_type_id": "id_tipo_negocio_fk"}),
    SUGGESTED_PRESENTATIONS: Catalog(
        "presentacion_sugerida",
        {"suggested_category_id": "id_categoria_sugerida_fk", "sort_order": "orden"},
    ),
    CREDIT_STATES: Catalog("estado_credito"),
    CREDIT_TERM_TYPES: Catalog("tipo_plazo_credito"),
    PAYMENT_FREQUENCIES: Catalog("frecuencia_pago"),
    DELIVERY_STATES: Catalog("estado_envio"),
    DELIVERY_OMISSION_REASONS: Catalog("motivo_omision"),
}


@cache
def rows(name: str) -> tuple[dict[str, Any], ...]:
    """Filas activas de un catálogo: `id`, `key`, `name` y sus columnas propias."""
    catalog = CATALOGS[name]
    primary_key = f"id_{catalog.table}_pk"
    columns = [primary_key, "clave", "nombre", *catalog.extras.values()]
    query = sql.SQL(
        "SELECT {columns} FROM cat.{table} WHERE id_estatus_fk = %s ORDER BY {pk}"
    ).format(
        columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
        table=sql.Identifier(f"cat_{catalog.table}"),
        pk=sql.Identifier(primary_key),
    )
    names = ["id", "key", "name", *catalog.extras]
    with connection.cursor() as cursor:
        cursor.execute(query, [STATUS_ACTIVE])
        return tuple(dict(zip(names, row, strict=True)) for row in cursor.fetchall())


def by_id(name: str) -> dict[int, dict[str, Any]]:
    return {int(row["id"]): row for row in rows(name)}


def everything() -> dict[str, tuple[dict[str, Any], ...]]:
    return {name: rows(name) for name in CATALOGS}
