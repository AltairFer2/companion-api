"""Sincronización: token de PowerSync, su llave pública y la subida de cambios."""

import uuid
from typing import Any

import jwt
import psycopg
import pytest
from django.conf import settings
from django.db import connection
from rest_framework.test import APIClient

from common import database, testing
from common.constants import ORIGIN_IDS, ORIGIN_SYNC
from common.permissions import ROLE_CASHIER, ROLE_VIEWER
from common.testing import Actor, acting_as

pytestmark = pytest.mark.django_db

UNIT_PIECE = 1
SECONDS_PER_MINUTE = 60
# Así nombra la base de datos sensibles; nada que baje a un dispositivo los lleva.
SENSITIVE_COLUMNS_SQL = """
    SELECT p.schemaname, p.tablename, a.attname
    FROM pg_publication_tables p
    JOIN pg_attribute a ON a.attrelid = format('%I.%I', p.schemaname, p.tablename)::regclass
    WHERE p.pubname = 'powersync' AND a.attnum > 0 AND NOT a.attisdropped
      AND (a.attname LIKE '%\\_cifrado' OR a.attname LIKE '%\\_huella'
           OR a.attname LIKE 'hash\\_%'
           OR a.attname IN ('id_llave_cifrado_fk', 'llave_envuelta'))
"""


def _operation(table: str, action: str, record_id: uuid.UUID, **payload: Any) -> dict[str, Any]:
    return {
        "key": str(uuid.uuid4()),
        "table": table,
        "action": action,
        "id": str(record_id),
        "payload": payload,
    }


def _upload(actor: Actor, *operations: dict[str, Any]) -> list[dict[str, Any]]:
    response = actor.post("/sync/upload/", {"operations": list(operations)})
    assert response.status_code == 200, response.data
    return list(response.data["results"])


def _brand_names(actor: Actor) -> list[str]:
    return [row["name"] for row in actor.get("/brands/", page_size=100).data["results"]]


# --- Token de PowerSync -----------------------------------------------------------


def test_powersync_validates_the_token_with_the_public_key(owner: Actor) -> None:
    keys = APIClient().get("/api/v1/sync/jwks/")
    assert keys.status_code == 200
    issued = owner.post("/sync/token/")
    assert issued.status_code == 200, issued.data
    assert issued.data["endpoint"] == settings.POWERSYNC_URL

    token = issued.data["token"]
    header = jwt.get_unverified_header(token)
    (key,) = keys.data["keys"]
    assert header["kid"] == key["kid"]
    assert set(key) == {"kty", "crv", "alg", "use", "kid", "x"}, "Sin la parte privada"
    claims = jwt.decode(
        token, jwt.PyJWK(key).key, algorithms=["EdDSA"], audience=settings.POWERSYNC_URL
    )
    assert claims["sub"] == str(owner.user_id)
    assert claims["tenant_id"] == str(owner.tenant_id)
    assert claims["branch_ids"] == [str(owner.branch_id)]
    assert claims["exp"] - claims["iat"] == settings.SYNC_TOKEN_MINUTES * SECONDS_PER_MINUTE


def test_the_token_needs_a_session() -> None:
    assert APIClient().post("/api/v1/sync/token/").status_code == 401


# --- Subida de cambios ------------------------------------------------------------


def test_a_change_made_offline_is_saved_once_even_if_resent(owner: Actor) -> None:
    operation = _operation("ope_marca", "create", uuid.uuid7(), name="Marca sin conexión")

    first = _upload(owner, operation)
    again = _upload(owner, operation)

    assert first[0]["status"] == again[0]["status"] == "accepted"
    assert _brand_names(owner).count("Marca sin conexión") == 1
    with acting_as(owner.tenant_id), connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_origen_operacion_fk FROM sis.sis_llave_idempotencia WHERE llave = %s",
            [operation["key"]],
        )
        assert cursor.fetchone() == (ORIGIN_IDS[ORIGIN_SYNC],)
        cursor.execute(
            "SELECT DISTINCT id_origen_operacion_fk FROM aud.aud_bitacora"
            " WHERE tabla = 'ope_marca' AND id_registro = %s",
            [operation["id"]],
        )
        assert cursor.fetchall() == [(ORIGIN_IDS[ORIGIN_SYNC],)], "La bitácora dice de dónde vino"


def test_a_reused_key_with_other_data_is_rejected(owner: Actor) -> None:
    operation = _operation("ope_marca", "create", uuid.uuid7(), name="Primera")
    _upload(owner, operation)

    (result,) = _upload(owner, {**operation, "payload": {"name": "Otra"}})

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "llave_idempotencia_reutilizada"
    assert "Otra" not in _brand_names(owner)


def test_a_rejected_change_does_not_stop_the_rest(owner: Actor) -> None:
    invalid = _operation("ope_marca", "create", uuid.uuid7(), name="")
    valid = _operation("ope_marca", "create", uuid.uuid7(), name="Sí se guarda")

    rejected, accepted = _upload(owner, invalid, valid)

    assert rejected["status"] == "rejected"
    assert rejected["error"]["code"] == "datos_invalidos"
    assert "name" in rejected["error"]["fields"]
    assert accepted["status"] == "accepted"
    assert "Sí se guarda" in _brand_names(owner)
    (resent,) = _upload(owner, invalid)
    assert resent["error"]["code"] == "datos_invalidos", "El rechazo también se recuerda"


@pytest.mark.parametrize("role", [ROLE_VIEWER, ROLE_CASHIER])
def test_offline_changes_keep_the_permissions_of_the_api(owner: Actor, role: str) -> None:
    person = testing.invite(owner, f"{role.lower()}-sync@example.com", role)

    (result,) = _upload(person, _operation("ope_marca", "create", uuid.uuid7(), name="Ajena"))

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "permission_denied"
    assert "Ajena" not in _brand_names(owner)


def test_the_server_wins_a_version_conflict_and_says_how_it_stands(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Original"}).data
    edited = owner.patch(f"/brands/{brand['id']}/", {"name": "Editada en caja"}).data

    stale = _operation(
        "ope_marca", "update", uuid.UUID(brand["id"]), name="Sin conexión", version=brand["version"]
    )
    (result,) = _upload(owner, stale)

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "conflicto_version"
    assert result["current"]["name"] == "Editada en caja"
    assert result["current"]["version"] == edited["version"]
    assert owner.get(f"/brands/{brand['id']}/").data["name"] == "Editada en caja"


def test_an_update_and_a_deactivation_go_through_the_service(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Por cambiar"}).data
    record_id = uuid.UUID(brand["id"])

    renamed, deactivated = _upload(
        owner,
        _operation("ope_marca", "update", record_id, name="Cambiada", version=brand["version"]),
        _operation("ope_marca", "deactivate", record_id),
    )

    assert renamed["status"] == deactivated["status"] == "accepted"
    stored = owner.get(f"/brands/{brand['id']}/", include_inactive="true").data
    assert stored["name"] == "Cambiada"
    assert stored["is_active"] is False


def test_a_product_with_its_presentations_is_created_offline(owner: Actor) -> None:
    variants = [{"sku": "SYNC-001", "price": "12.50", "cost": "8"}]
    operation = _operation(
        "ope_producto", "create", uuid.uuid7(), name="Lápiz", unit_id=UNIT_PIECE, variants=variants
    )

    (result,) = _upload(owner, operation)

    assert result["status"] == "accepted", result
    product = owner.get(f"/products/{operation['id']}/").data
    assert [variant["sku"] for variant in product["variants"]] == ["SYNC-001"]


def test_another_business_cannot_change_a_record_offline(owner: Actor, other_owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "De La Central"}).data

    (result,) = _upload(
        other_owner,
        _operation("ope_marca", "update", uuid.UUID(brand["id"]), name="Robada"),
    )

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "no_encontrado"
    assert owner.get(f"/brands/{brand['id']}/").data["name"] == "De La Central"


@pytest.mark.parametrize(
    ("table", "action", "code"),
    [
        ("sis_usuario", "create", "recurso_no_sincronizable"),
        ("ope_variante", "create", "accion_no_permitida"),
        ("ope_venta", "deactivate", "accion_no_permitida"),
    ],
)
def test_only_what_the_api_offers_can_be_changed_offline(
    owner: Actor, table: str, action: str, code: str
) -> None:
    (result,) = _upload(owner, _operation(table, action, uuid.uuid7()))

    assert result["status"] == "rejected"
    assert result["error"]["code"] == code


def test_an_upload_has_a_size_limit(owner: Actor) -> None:
    too_many = [
        _operation("ope_marca", "create", uuid.uuid7(), name=f"Marca {number}")
        for number in range(settings.SYNC_MAX_OPERATIONS + 1)
    ]

    response = owner.post("/sync/upload/", {"operations": too_many})

    assert response.status_code == 400
    assert response.data["code"] == "datos_invalidos"


def test_uploading_needs_a_session() -> None:
    response = APIClient().post("/api/v1/sync/upload/", {"operations": []}, format="json")
    assert response.status_code == 401


# --- Lo que baja a los dispositivos -------------------------------------------------


def _database_name() -> str:
    return str(settings.DATABASES["default"]["NAME"])


def test_no_published_table_carries_sensitive_data() -> None:
    with database.supervisor_connection(_database_name()) as supervisor:
        assert supervisor.execute(SENSITIVE_COLUMNS_SQL).fetchall() == []


def test_powersync_can_read_every_published_table_whole() -> None:
    """PowerSync copia cada tabla con `SELECT *`: un permiso por columna no basta."""
    with database.supervisor_connection(_database_name()) as supervisor:
        unreadable = supervisor.execute(
            """
            SELECT schemaname, tablename FROM pg_publication_tables
            WHERE pubname = 'powersync' AND NOT has_table_privilege(
                'companion_lectura', format('%I.%I', schemaname, tablename), 'SELECT')
            """
        ).fetchall()
        published = supervisor.execute(
            "SELECT count(*) FROM pg_publication_tables WHERE pubname = 'powersync'"
        ).fetchone()
    assert unreadable == []
    assert published is not None and published[0] > 0


def test_a_table_with_sensitive_data_cannot_be_published() -> None:
    with (
        database.supervisor_connection(_database_name()) as supervisor,
        pytest.raises(psycopg.errors.RaiseException, match="datos sensibles"),
    ):
        supervisor.execute("CALL sis.publicar_para_dispositivos('ope', 'ope_cliente_contacto')")
