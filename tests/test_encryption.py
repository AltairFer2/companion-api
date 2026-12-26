"""Cifrado en dos capas y rotación de la llave de la segunda capa."""

import uuid
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from common import encryption, rotation
from common.constants import ROTATION_COMPLETED, ROTATION_FAILED, STATUS_INACTIVE
from common.models import EncryptionKey, KeyRotation
from common.permissions import ROLE_CASHIER
from common.testing import Actor, acting_as
from modules.iam.models import Invitation, User

pytestmark = pytest.mark.django_db

WHERE = {"table": "ope_cliente", "column": "telefono_cifrado"}


@pytest.fixture
def key(db: None) -> EncryptionKey:
    with acting_as(None):
        return encryption.current_key()


# --- Las dos capas ---------------------------------------------------------------


def test_round_trip(key: EncryptionKey) -> None:
    record_id = uuid.uuid7()

    sealed = encryption.encrypt("+5215512345678", key=key, record_id=record_id, **WHERE)

    assert b"5512345678" not in sealed
    assert (
        encryption.decrypt(sealed, key_id=key.id, record_id=record_id, **WHERE) == "+5215512345678"
    )


def test_the_same_value_never_encrypts_twice_the_same(key: EncryptionKey) -> None:
    record_id = uuid.uuid7()

    first = encryption.encrypt("hola", key=key, record_id=record_id, **WHERE)
    second = encryption.encrypt("hola", key=key, record_id=record_id, **WHERE)

    assert first != second


def test_a_value_copied_to_another_row_or_column_does_not_open(key: EncryptionKey) -> None:
    record_id = uuid.uuid7()
    sealed = encryption.encrypt("secreto", key=key, record_id=record_id, **WHERE)

    with pytest.raises(encryption.DecryptionError):
        encryption.decrypt(sealed, key_id=key.id, record_id=uuid.uuid7(), **WHERE)
    with pytest.raises(encryption.DecryptionError):
        encryption.decrypt(
            sealed, key_id=key.id, record_id=record_id, table="ope_cliente", column="correo_cifrado"
        )


def test_a_tampered_value_does_not_open(key: EncryptionKey) -> None:
    record_id = uuid.uuid7()
    sealed = bytearray(encryption.encrypt("secreto", key=key, record_id=record_id, **WHERE))
    sealed[-1] ^= 0x01

    with pytest.raises(encryption.DecryptionError):
        encryption.decrypt(bytes(sealed), key_id=key.id, record_id=record_id, **WHERE)


def test_both_layers_are_needed(key: EncryptionKey, settings: object) -> None:
    """Con la llave de rotación pero otra llave maestra, el dato no se abre."""
    record_id = uuid.uuid7()
    sealed = encryption.encrypt("secreto", key=key, record_id=record_id, **WHERE)
    rotation_key = encryption.rotation_key(key.id)

    first_layer = encryption._open(
        rotation_key, sealed[1:], b"ope_cliente|telefono_cifrado|" + str(record_id).encode()
    )
    assert b"secreto" not in first_layer

    settings.MASTER_KEY = bytes(32)  # type: ignore[attr-defined]
    with pytest.raises(encryption.DecryptionError):
        encryption.decrypt(sealed, key_id=key.id, record_id=record_id, **WHERE)


def test_the_rotation_key_is_stored_wrapped(key: EncryptionKey) -> None:
    plain = encryption.rotation_key(key.id)

    assert len(plain) == encryption.KEY_BYTES
    assert plain not in bytes(key.wrapped_key)


def test_fingerprint_is_stable_and_bound_to_its_column() -> None:
    first = encryption.fingerprint("ana@example.com", table="sis_usuario", column="correo_huella")
    again = encryption.fingerprint("ana@example.com", table="sis_usuario", column="correo_huella")
    other = encryption.fingerprint("ana@example.com", table="ope_cliente", column="correo_huella")

    assert first == again != other
    assert len(first) == 32


def test_normalizers() -> None:
    assert encryption.normalize_email("  Ana@Example.COM ") == "ana@example.com"
    assert encryption.normalize_phone("+52 (55) 1234-5678") == "+525512345678"
    assert encryption.normalize_phone("sin número") == ""


@pytest.mark.parametrize(
    ("captured", "stored"),
    [
        ("5512345678", "+525512345678"),
        ("(55) 1234-5678", "+525512345678"),
        ("+5512345678", "+5512345678"),
        ("+1 415 555 2671", "+14155552671"),
        ("+45 12 34 56 78", "+4512345678"),
        ("+55 11 91234 5678", "+5511912345678"),
        ("525512345678", "+525512345678"),
        ("123456789", "+123456789"),
        ("+525512345678", "+525512345678"),
    ],
)
def test_only_ten_digits_without_a_plus_get_the_mexican_code(captured: str, stored: str) -> None:
    assert encryption.normalize_phone(captured) == stored
    # Volver a guardar lo ya guardado nunca lo cambia: así lo hace la rotación de llaves.
    assert encryption.normalize_phone(stored) == stored


# --- En los modelos ---------------------------------------------------------------


def test_a_model_reads_its_sensitive_data_in_clear(owner: Actor) -> None:
    user = User.objects.get(pk=owner.user_id)

    assert user.email == owner.email
    assert owner.email.encode() not in bytes(user.email_encrypted)
    assert User.objects.filter(
        email_fingerprint=User.email.fingerprint_of(owner.email.upper())
    ).exists()


def test_every_encrypted_column_is_known_to_the_rotation() -> None:
    """Una columna cifrada que la rotación no conozca quedaría ilegible al retirar su llave."""
    known = {
        (model._meta.db_table, encryption.column_of(model, text.storage))
        for model in encryption.encrypted_models()
        for text in model.encrypted_texts()
    }
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema IN ('sis', 'ope', 'cat', 'aud') AND column_name LIKE %s",
            ["%\\_cifrado"],
        )
        in_database = {(table, column) for table, column in cursor.fetchall()}

    assert known == in_database


# --- Rotación ---------------------------------------------------------------------


def _pending_invitation(owner: Actor, email: str) -> str:
    roles = owner.get("/roles/").data["results"]
    role_id = next(role["id"] for role in roles if role["name"] == ROLE_CASHIER)
    return str(owner.post("/invitations/", {"email": email, "role": role_id}).data["id"])


def test_rotation_reencrypts_everything_and_retires_the_old_key(
    owner: Actor, other_owner: Actor
) -> None:
    invitation_id = _pending_invitation(owner, "cajera@example.com")
    user_before = User.objects.get(pk=owner.user_id)
    old_key_id = user_before.encryption_key_id

    result = rotation.rotate(batch_size=1)

    user = User.objects.get(pk=owner.user_id)
    assert result.state_id == ROTATION_COMPLETED
    assert result.processed_records >= 3
    assert user.encryption_key_id == result.new_key_id != old_key_id
    assert user.email == owner.email
    assert bytes(user.email_encrypted) != bytes(user_before.email_encrypted)
    assert bytes(user.email_fingerprint) == bytes(user_before.email_fingerprint)
    # No cuenta como un cambio del negocio: no sube la versión ni cambia quién lo actualizó.
    assert user.version == user_before.version
    assert user.updated_at == user_before.updated_at

    with acting_as(owner.tenant_id):
        invitation = Invitation.objects.get(pk=invitation_id)
        assert invitation.encryption_key_id == result.new_key_id
        assert invitation.email == "cajera@example.com"

    with acting_as(None):
        old_key = EncryptionKey.all_objects.get(pk=old_key_id)
        assert old_key.status_id == STATUS_INACTIVE
        assert old_key.retired_at is not None
        assert encryption.current_key().id == result.new_key_id
        assert not User.all_objects.filter(encryption_key_id=old_key_id).exists()


def test_new_data_uses_the_new_key_after_rotating(owner: Actor) -> None:
    result = rotation.rotate()

    invitation_id = _pending_invitation(owner, "nueva@example.com")

    with acting_as(owner.tenant_id):
        assert Invitation.objects.get(pk=invitation_id).encryption_key_id == result.new_key_id
    # Y la persona puede seguir entrando: su correo se compara por huella, que no rota.
    assert owner.post("/auth/refresh/", {"refresh_token": owner.refresh_token}).status_code == 200


def test_rotation_runs_only_when_due(owner: Actor) -> None:
    assert rotation.is_due() is False
    assert rotation.rotate_if_due() is None

    with acting_as(None):
        EncryptionKey.objects.update(activated_at=timezone.now() - timedelta(days=91))

    assert rotation.is_due() is True
    assert rotation.rotate_if_due() is not None
    assert rotation.is_due() is False


def test_an_interrupted_rotation_resumes(owner: Actor, monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*args: object, **kwargs: object) -> int:
        raise RuntimeError(f"dato sensible de {owner.email}")

    with monkeypatch.context() as patch:
        patch.setattr(encryption, "reencrypt_batch", explode)
        with pytest.raises(RuntimeError):
            rotation.rotate()

    with acting_as(None):
        failed = KeyRotation.objects.get()
        assert failed.state_id == ROTATION_FAILED
        # Solo la clase del error: el mensaje podría traer datos de personas.
        assert failed.last_error == "RuntimeError"
    assert rotation.is_due() is True

    resumed = rotation.rotate()

    assert resumed.id == failed.id
    assert resumed.state_id == ROTATION_COMPLETED
    assert User.objects.get(pk=owner.user_id).encryption_key_id == resumed.new_key_id
    with acting_as(None):
        assert EncryptionKey.objects.count() == 1


def test_rotation_command(owner: Actor, capsys: pytest.CaptureFixture[str]) -> None:
    call_command("rotate_keys")
    assert "Todavía no toca" in capsys.readouterr().out

    call_command("rotate_keys", "--ahora", "--lote", "50")
    assert "Rotación completada" in capsys.readouterr().out
