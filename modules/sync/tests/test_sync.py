"""Sincronización: token de PowerSync, su llave pública y la subida de cambios."""

import re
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


# La app encadena a esta versión lo que se guarda de un registro recién dado de alta,
# sin esperar a que baje. Si un alta dejara otra, esas ediciones saldrían en conflicto.
INITIAL_VERSION = 1
NEW_RECORDS = [
    ("ope_marca", "/brands/", {"name": "Marca nueva"}),
    ("ope_categoria", "/categories/", {"name": "Categoría nueva"}),
    (
        "ope_producto",
        "/products/",
        {
            "name": "Cuaderno nuevo",
            "variants": [
                {"name": "Profesional", "sku": "NUE-PRO", "price": "45.30"},
                {"name": "Francés", "sku": "NUE-FRA", "price": "38.00"},
                {"name": "Italiano", "sku": "NUE-ITA", "price": "32.50"},
            ],
        },
    ),
]


@pytest.mark.parametrize(("table", "path", "payload"), NEW_RECORDS)
def test_a_record_created_offline_starts_at_version_one(
    owner: Actor, table: str, path: str, payload: dict[str, Any]
) -> None:
    record_id = uuid.uuid7()

    (created,) = _upload(owner, _operation(table, "create", record_id, **payload))

    assert created["status"] == "accepted", created
    stored = owner.get(f"{path}{record_id}/").data
    assert stored["version"] == INITIAL_VERSION
    assert len(stored.get("variants", [])) == len(payload.get("variants", []))
    (edited,) = _upload(
        owner,
        _operation(table, "update", record_id, name="Otro nombre", version=INITIAL_VERSION),
    )
    assert edited["status"] == "accepted", edited
    assert owner.get(f"{path}{record_id}/").data["version"] == INITIAL_VERSION + 1


@pytest.mark.parametrize(("table", "path", "payload"), NEW_RECORDS)
def test_a_record_created_online_starts_at_version_one(
    owner: Actor, table: str, path: str, payload: dict[str, Any]
) -> None:
    created = owner.post(path, payload)

    assert created.status_code == 201, created.data
    assert created.data["version"] == INITIAL_VERSION
    assert owner.get(f"{path}{created.data['id']}/").data["version"] == INITIAL_VERSION, table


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


# --- Presentaciones: la versión del producto es la revisión del conjunto ----------


def _two_presentation_product(actor: Actor) -> dict[str, Any]:
    variants = [
        {"name": "Profesional", "sku": "CONF-PRO", "price": "45.30", "cost": "30"},
        {"name": "Francés", "sku": "CONF-FRA", "price": "38.00", "cost": "25"},
    ]
    response = actor.post("/products/", {"name": "Cuaderno conflicto", "variants": variants})
    assert response.status_code == 201, response.data
    return dict(response.data)


def _form_save(
    product: dict[str, Any], price: str, *, version: int | None, key: str | None = None
) -> dict[str, Any]:
    """Lo que sube el formulario: el producto con todas sus presentaciones, una con
    otro precio, y la versión que el cliente tenía al abrirlo."""
    variants = [
        {key_: variant[key_] for key_ in ("id", "name", "sku", "price", "cost")}
        for variant in product["variants"]
    ]
    for variant in variants:
        if variant["sku"] == "CONF-PRO":
            variant["price"] = price
    operation = _operation(
        "ope_producto", "update", uuid.UUID(product["id"]), variants=variants, version=version
    )
    if key is not None:
        operation["key"] = key
    return operation


def _presentations(actor: Actor, product_id: str) -> dict[str, dict[str, Any]]:
    product = actor.get(f"/products/{product_id}/").data
    return {variant["sku"]: variant for variant in product["variants"]}


def test_a_late_presentation_edit_loses_against_the_one_already_saved(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    opened_version = product["version"]
    (web,) = _upload(owner, _form_save(product, "47.50", version=opened_version))
    assert web["status"] == "accepted", web
    after_web = _presentations(owner, product["id"])

    (phone,) = _upload(owner, _form_save(product, "46.40", version=opened_version))

    assert phone["status"] == "rejected"
    assert phone["error"]["code"] == "conflicto_version"
    assert phone["current"]["version"] > opened_version
    current_prices = {v["sku"]: v["price"] for v in phone["current"]["variants"]}
    assert current_prices["CONF-PRO"] == "47.50"
    assert _presentations(owner, product["id"]) == after_web, "Nada cambió con el rechazo"
    assert after_web["CONF-PRO"]["price"] == "47.50"
    assert after_web["CONF-FRA"]["price"] == "38.00"


def test_each_save_moves_the_product_version_once(owner: Actor) -> None:
    product = _two_presentation_product(owner)

    (saved,) = _upload(owner, _form_save(product, "47.50", version=product["version"]))

    assert saved["status"] == "accepted", saved
    stored = owner.get(f"/products/{product['id']}/").data
    assert stored["version"] == product["version"] + 1
    renamed = owner.patch(
        f"/products/{product['id']}/", {"name": "Cuaderno renombrado", "version": stored["version"]}
    )
    assert renamed.status_code == 200, renamed.data
    assert renamed.data["version"] == stored["version"] + 1


def test_a_resent_presentation_save_is_still_applied_once(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    operation = _form_save(product, "47.50", version=product["version"])

    first = _upload(owner, operation)
    again = _upload(owner, operation)

    assert first[0]["status"] == again[0]["status"] == "accepted"
    stored = owner.get(f"/products/{product['id']}/").data
    assert stored["version"] == product["version"] + 1


def test_editing_a_presentation_directly_outdates_the_form(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    variant_id = _presentations(owner, product["id"])["CONF-PRO"]["id"]
    variant = owner.get(f"/variants/{variant_id}/").data
    direct = owner.patch(
        f"/variants/{variant['id']}/", {"price": "47.50", "version": variant["version"]}
    )
    assert direct.status_code == 200, direct.data

    (phone,) = _upload(owner, _form_save(product, "46.40", version=product["version"]))

    assert phone["status"] == "rejected"
    assert phone["error"]["code"] == "conflicto_version"
    assert _presentations(owner, product["id"])["CONF-PRO"]["price"] == "47.50"


def test_an_import_outdates_the_form(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    content = b"SKU,Nombre,Precio\nCONF-PRO,Cuaderno conflicto,47.50\n"
    imported = testing.import_file(owner, "products", content, confirm=True)
    assert imported.data["totals"] == {"created": 0, "updated": 1, "failed": 0}, imported.data

    (phone,) = _upload(owner, _form_save(product, "46.40", version=product["version"]))

    assert phone["status"] == "rejected"
    assert phone["error"]["code"] == "conflicto_version"
    assert _presentations(owner, product["id"])["CONF-PRO"]["price"] == "47.50"


def test_a_second_request_with_the_same_stale_version_is_rejected(owner: Actor) -> None:
    """La API no adivina que dos guardados vienen del mismo dispositivo: el segundo
    con la versión que ya superó el primero se rechaza. Encadenarlos le toca a la app."""
    product = _two_presentation_product(owner)
    opened_version = product["version"]
    first = _form_save(product, "46.40", version=opened_version, key="dispositivo:1")
    second = _form_save(product, "46.50", version=opened_version, key="dispositivo:4")

    accepted, rejected = _upload(owner, first, second)

    assert accepted["status"] == "accepted", accepted
    assert rejected["status"] == "rejected"
    assert rejected["error"]["code"] == "conflicto_version"
    assert rejected["current"]["version"] == opened_version + 1
    assert _presentations(owner, product["id"])["CONF-PRO"]["price"] == "46.40"


def test_the_next_save_of_a_chain_uses_the_version_plus_one(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    opened_version = product["version"]
    first = _form_save(product, "46.40", version=opened_version)
    second = _form_save(product, "46.50", version=opened_version + 1)

    results = _upload(owner, first, second)

    assert [result["status"] for result in results] == ["accepted", "accepted"], results
    assert _presentations(owner, product["id"])["CONF-PRO"]["price"] == "46.50"
    assert owner.get(f"/products/{product['id']}/").data["version"] == opened_version + 2


def test_a_save_without_own_columns_still_moves_the_version_once(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Sin cambios"}).data

    (result,) = _upload(
        owner, _operation("ope_marca", "update", uuid.UUID(brand["id"]), version=brand["version"])
    )

    assert result["status"] == "accepted", result
    stored = owner.get(f"/brands/{brand['id']}/").data
    assert stored["name"] == "Sin cambios"
    assert stored["version"] == brand["version"] + 1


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


# --- Inactivar con la versión que el dispositivo conocía --------------------------


def test_a_late_deactivation_loses_against_an_edit_already_saved(owner: Actor) -> None:
    # Un dispositivo encola la inactivación en la versión N; otro guarda una edición.
    brand = owner.post("/brands/", {"name": "Original"}).data
    edited = owner.patch(f"/brands/{brand['id']}/", {"name": "Editada en caja"}).data
    assert edited["version"] > brand["version"]

    late = _operation("ope_marca", "deactivate", uuid.UUID(brand["id"]), version=brand["version"])
    (result,) = _upload(owner, late)

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "conflicto_version"
    assert result["current"]["name"] == "Editada en caja"
    assert result["current"]["is_active"] is True
    assert result["current"]["version"] == edited["version"]
    stored = owner.get(f"/brands/{brand['id']}/").data
    assert (stored["name"], stored["is_active"], stored["version"]) == (
        "Editada en caja",
        True,
        edited["version"],
    )
    # Reenviada con su misma llave, sigue rechazada.
    (resent,) = _upload(owner, late)
    assert resent["status"] == "rejected"
    assert resent["error"]["code"] == "conflicto_version"
    assert owner.get(f"/brands/{brand['id']}/").data["is_active"] is True


def test_a_late_deactivation_of_a_product_keeps_its_newer_presentations(owner: Actor) -> None:
    product = _two_presentation_product(owner)
    (saved,) = _upload(owner, _form_save(product, "47.00", version=product["version"]))
    assert saved["status"] == "accepted"

    (late,) = _upload(
        owner,
        _operation(
            "ope_producto", "deactivate", uuid.UUID(product["id"]), version=product["version"]
        ),
    )

    assert late["status"] == "rejected"
    assert late["error"]["code"] == "conflicto_version"
    stored = owner.get(f"/products/{product['id']}/").data
    assert stored["is_active"] is True
    assert _presentations(owner, product["id"])["CONF-PRO"]["price"] == "47.00"


def test_a_deactivation_with_the_current_version_is_applied(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Original"}).data
    edited = owner.patch(f"/brands/{brand['id']}/", {"name": "Editada"}).data

    (result,) = _upload(
        owner,
        _operation("ope_marca", "deactivate", uuid.UUID(brand["id"]), version=edited["version"]),
    )

    assert result["status"] == "accepted"
    stored = owner.get(f"/brands/{brand['id']}/", include_inactive="true").data
    assert stored["is_active"] is False
    assert stored["name"] == "Editada"
    assert stored["version"] == edited["version"] + 1


def test_a_business_rule_still_rejects_a_deactivation_with_the_current_version(
    owner: Actor,
) -> None:
    category = owner.post("/categories/", {"name": "Escolar"}).data
    product = owner.post(
        "/products/",
        {
            "name": "Cuaderno",
            "unit_id": UNIT_PIECE,
            "category": category["id"],
            "variants": [{"sku": "CUA-USO", "price": "45.50", "cost": "30"}],
        },
    )
    assert product.status_code == 201, product.data
    record_id = uuid.UUID(category["id"])

    (in_use,) = _upload(
        owner, _operation("ope_categoria", "deactivate", record_id, version=category["version"])
    )

    assert in_use["status"] == "rejected"
    assert in_use["error"]["code"] == "categoria_en_uso"
    assert "current" not in in_use
    assert owner.get(f"/categories/{category['id']}/").data["is_active"] is True
    # Vencida y además en uso: primero cuenta la versión.
    renamed = owner.patch(f"/categories/{category['id']}/", {"name": "Escolar y oficina"}).data
    (late,) = _upload(
        owner, _operation("ope_categoria", "deactivate", record_id, version=category["version"])
    )
    assert late["error"]["code"] == "conflicto_version"
    assert late["current"]["version"] == renamed["version"]
    assert owner.get(f"/categories/{category['id']}/").data["is_active"] is True


@pytest.mark.parametrize("payload", [{}, {"version": None}])
def test_a_deactivation_without_a_version_is_applied_as_before(
    owner: Actor, payload: dict[str, Any]
) -> None:
    # Un cliente que no manda la versión inactiva aunque otro haya editado antes.
    brand = owner.post("/brands/", {"name": "Original"}).data
    owner.patch(f"/brands/{brand['id']}/", {"name": "Editada"})

    (result,) = _upload(
        owner, _operation("ope_marca", "deactivate", uuid.UUID(brand["id"]), **payload)
    )

    assert result["status"] == "accepted"
    stored = owner.get(f"/brands/{brand['id']}/", include_inactive="true").data
    assert stored["is_active"] is False


def test_a_deactivation_with_a_version_that_is_not_a_number_is_rejected(owner: Actor) -> None:
    brand = owner.post("/brands/", {"name": "Original"}).data

    (result,) = _upload(
        owner, _operation("ope_marca", "deactivate", uuid.UUID(brand["id"]), version="siete")
    )

    assert result["status"] == "rejected"
    assert result["error"]["code"] == "datos_invalidos"
    assert "version" in result["error"]["fields"]
    assert owner.get(f"/brands/{brand['id']}/").data["is_active"] is True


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


def test_devices_only_receive_published_tables() -> None:
    """Una consulta de las reglas sobre una tabla sin publicar rompe la sincronización."""
    rules = (settings.BASE_DIR / "powersync" / "sync-config.yaml").read_text(encoding="utf-8")
    synced = set(re.findall(r'FROM "\w+"\."(\w+)"', rules))
    with database.supervisor_connection(_database_name()) as supervisor:
        published = {
            row[0]
            for row in supervisor.execute(
                "SELECT tablename FROM pg_publication_tables WHERE pubname = 'powersync'"
            )
        }

    assert synced <= published
    assert {"ope_envio_ticket", "cat_estado_envio", "cat_motivo_omision"} <= synced
    assert published.isdisjoint({"ope_envio_ticket_contenido", "ope_plantilla_ticket"})


def test_a_table_with_sensitive_data_cannot_be_published() -> None:
    with (
        database.supervisor_connection(_database_name()) as supervisor,
        pytest.raises(psycopg.errors.RaiseException, match="datos sensibles"),
    ):
        supervisor.execute("CALL sis.publicar_para_dispositivos('ope', 'ope_cliente_contacto')")
