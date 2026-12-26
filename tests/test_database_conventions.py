"""La base cumple las reglas de `docs/convenciones-bd.md`.

Estas pruebas leen el catálogo de PostgreSQL, así que cubren también las tablas
que se agreguen después sin tener que tocarlas.
"""

import re

import pytest
from django.apps import apps
from django.db import connection

from common.constants import ACTION_IDS, MODULE_IDS, ORIGIN_IDS, PLATFORM_IDS
from common.events import EVENT_TYPE_IDS
from modules.messaging import models as messaging

pytestmark = pytest.mark.django_db

DELIVERY_STATE_IDS = {
    "pendiente": messaging.DELIVERY_PENDING,
    "enviado": messaging.DELIVERY_SENT,
    "fallido": messaging.DELIVERY_FAILED,
    "omitido": messaging.DELIVERY_OMITTED,
}
OMISSION_REASON_IDS = {
    "sin_telefono": messaging.OMITTED_NO_PHONE,
    "sin_consentimiento": messaging.OMITTED_NO_CONSENT,
    "venta_cancelada": messaging.OMITTED_CANCELLED_SALE,
    "venta_tardia": messaging.OMITTED_LATE_SALE,
    "limite_diario": messaging.OMITTED_DAILY_LIMIT,
}

SCHEMAS = ("sis", "cat", "ope", "aud")
AUDIT_COLUMNS = {"version", "creado_por", "creado_en", "actualizado_por", "actualizado_en"}
# Las dos únicas tablas sin estatus, documentadas en las convenciones.
WITHOUT_STATUS = {"cat_estatus", "aud_bitacora"}
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")
ENGLISH_WORDS = re.compile(
    r"(^|_)(id_.*_id|created|updated|deleted|name|status|user|tenant|key)(_|$)"
)


def _query(sql: str) -> list[tuple[str, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, [list(SCHEMAS)])
        rows: list[tuple[str, ...]] = cursor.fetchall()
        return rows


def _tables() -> list[tuple[str, str]]:
    return _query(  # type: ignore[return-value]
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_schema = ANY(%s) AND table_type = 'BASE TABLE' ORDER BY 1, 2"
    )


def _columns() -> dict[str, dict[str, str]]:
    columns: dict[str, dict[str, str]] = {}
    for table, column, data_type in _query(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = ANY(%s)"
    ):
        columns.setdefault(table, {})[column] = data_type
    return columns


def _constraints() -> list[tuple[str, str, str, str]]:
    """(tabla, nombre, tipo, columnas) de cada restricción."""
    return _query(  # type: ignore[return-value]
        """
        SELECT tabla.relname, restriccion.conname, restriccion.contype::text,
               coalesce((SELECT string_agg(columna.attname, ',' ORDER BY posicion.orden)
                         FROM unnest(restriccion.conkey)
                              WITH ORDINALITY AS posicion(numero, orden)
                         JOIN pg_attribute AS columna
                           ON columna.attrelid = tabla.oid
                          AND columna.attnum = posicion.numero), '')
        FROM pg_constraint AS restriccion
        JOIN pg_class AS tabla ON tabla.oid = restriccion.conrelid
        JOIN pg_namespace AS esquema ON esquema.oid = tabla.relnamespace
        WHERE esquema.nspname = ANY(%s) AND restriccion.contype IN ('p', 'f', 'u', 'c')
        """
    )


def test_only_the_four_schemas_exist() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg\\_%' "
            "AND nspname NOT IN ('information_schema', 'public') ORDER BY 1"
        )
        assert [row[0] for row in cursor.fetchall()] == sorted(SCHEMAS)
        cursor.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
        )
        assert cursor.fetchone()[0] == 0


def test_every_table_is_named_after_its_schema() -> None:
    wrong = [
        f"{schema}.{table}" for schema, table in _tables() if not table.startswith(f"{schema}_")
    ]

    assert wrong == []
    assert len(_tables()) > 30


def test_every_identifier_is_lowercase_and_in_spanish() -> None:
    columns = _columns()
    names = set(columns) | {column for cols in columns.values() for column in cols}
    names |= {name for _, name, _, _ in _constraints()}

    assert [name for name in sorted(names) if not IDENTIFIER.match(name)] == []
    assert [name for name in sorted(names) if ENGLISH_WORDS.search(name)] == []


def test_every_table_has_its_named_primary_key() -> None:
    primary = {table: (name, cols) for table, name, kind, cols in _constraints() if kind == "p"}
    wrong = []
    for _, table in _tables():
        short = table[4:]
        if primary.get(table) != (f"{short}_pk", f"id_{short}_pk"):
            wrong.append((table, primary.get(table)))

    assert wrong == []


def test_constraints_follow_the_naming_rule() -> None:
    suffix = {"f": "fk", "u": "uq", "c": "ck"}
    wrong = [
        (table, name)
        for table, name, kind, _ in _constraints()
        if kind != "p" and not re.fullmatch(rf"{re.escape(table[4:])}_{suffix[kind]}\d+", name)
    ]

    assert wrong == []


def test_foreign_keys_are_numbered_in_order_without_gaps() -> None:
    numbers: dict[str, list[int]] = {}
    for table, name, kind, _ in _constraints():
        if kind == "f":
            numbers.setdefault(table, []).append(int(name.rsplit("_fk", 1)[1]))

    assert {
        table: sorted(found) for table, found in numbers.items() if len(set(found)) != len(found)
    } == {}


def test_every_fk_column_has_its_constraint() -> None:
    constrained = {(table, cols) for table, _, kind, cols in _constraints() if kind == "f"}
    # La bitácora apunta a registros de cualquier tabla y debe sobrevivirlos.
    exempt = {("aud_bitacora", "id_dispositivo_fk")}
    missing = [
        (table, column)
        for table, cols in _columns().items()
        for column in cols
        if column.endswith("_fk")
        and (table, column) not in constrained
        and (table, column) not in exempt
    ]

    assert missing == []


def test_every_table_has_the_common_columns() -> None:
    incomplete = {}
    for table, cols in _columns().items():
        expected = AUDIT_COLUMNS | (set() if table in WITHOUT_STATUS else {"id_estatus_fk"})
        if expected - cols.keys():
            incomplete[table] = sorted(expected - cols.keys())

    assert incomplete == {}


def test_dates_always_carry_their_time_zone() -> None:
    naive = [
        (table, column)
        for table, cols in _columns().items()
        for column, data_type in cols.items()
        if data_type == "timestamp without time zone"
    ]

    assert naive == []


def test_money_and_quantities_are_never_floating_point() -> None:
    floating = [
        (table, column)
        for table, cols in _columns().items()
        for column, data_type in cols.items()
        if data_type in ("real", "double precision", "money")
    ]

    assert floating == []


def test_there_are_no_indexes_beyond_the_constraints() -> None:
    extra = _query(
        """
        SELECT indice.relname
        FROM pg_index AS definicion
        JOIN pg_class AS indice ON indice.oid = definicion.indexrelid
        JOIN pg_namespace AS esquema ON esquema.oid = indice.relnamespace
        LEFT JOIN pg_constraint AS restriccion ON restriccion.conindid = definicion.indexrelid
        WHERE esquema.nspname = ANY(%s) AND restriccion.oid IS NULL
        """
    )

    assert extra == []


def test_every_table_has_its_audit_and_log_triggers() -> None:
    triggers: dict[str, set[str]] = {}
    for table, trigger in _query(
        """
        SELECT tabla.relname, disparador.tgname
        FROM pg_trigger AS disparador
        JOIN pg_class AS tabla ON tabla.oid = disparador.tgrelid
        JOIN pg_namespace AS esquema ON esquema.oid = tabla.relnamespace
        WHERE esquema.nspname = ANY(%s) AND NOT disparador.tgisinternal
        """
    ):
        triggers.setdefault(table, set()).add(trigger)
    missing = {}
    for _, table in _tables():
        # La bitácora no se audita a sí misma.
        expected = (
            set()
            if table == "aud_bitacora"
            else {f"{table[4:]}_auditoria", f"{table[4:]}_bitacora"}
        )
        if expected - triggers.get(table, set()):
            missing[table] = sorted(expected - triggers.get(table, set()))

    assert missing == {}


def test_sensitive_columns_never_reach_the_replication_user() -> None:
    exposed = _query(
        """
        SELECT table_name, column_name
        FROM information_schema.column_privileges
        WHERE table_schema = ANY(%s) AND grantee = 'companion_lectura'
          AND (column_name LIKE '%%\\_cifrado' OR column_name LIKE '%%\\_huella'
               OR column_name LIKE 'hash\\_%%' OR column_name = 'llave_envuelta')
        """
    )

    assert exposed == []


# --- Los modelos corresponden a las tablas -----------------------------------------


def test_every_model_matches_its_table_column_by_column() -> None:
    columns = _columns()
    mismatches = {}
    for model in apps.get_models():
        table = model._meta.db_table
        declared = {field.column for field in model._meta.concrete_fields}
        actual = set(columns.get(table, {}))
        if declared != actual:
            mismatches[model.__name__] = {
                "sobran_en_modelo": sorted(declared - actual),
                "faltan_en_modelo": sorted(actual - declared),
            }

    assert mismatches == {}


def test_no_model_is_managed_by_django() -> None:
    assert [model.__name__ for model in apps.get_models() if model._meta.managed] == []


# --- Las constantes del código corresponden a los catálogos -------------------------


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ("modulo", MODULE_IDS),
        ("accion", ACTION_IDS),
        ("plataforma", PLATFORM_IDS),
        ("origen_operacion", ORIGIN_IDS),
        ("tipo_evento", EVENT_TYPE_IDS),
        ("estado_envio", DELIVERY_STATE_IDS),
        ("motivo_omision", OMISSION_REASON_IDS),
    ],
)
def test_constants_match_the_catalogs(table: str, expected: dict[str, int]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT clave, id_{table}_pk FROM cat.cat_{table}")  # noqa: S608
        assert dict(cursor.fetchall()) == expected
