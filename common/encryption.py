"""Cifrado de la información sensible en dos capas.

1. Primera capa: la llave maestra, que vive en la variable de entorno
   `COMPANION_LLAVE_MAESTRA` y nunca cambia.
2. Segunda capa: la llave de rotación vigente de `sis_llave_cifrado`, que se
   guarda envuelta con la llave maestra y se rota cada vez que se decida.

Un dato se cifra primero con la maestra y el resultado se vuelve a cifrar con
la de rotación (AES-256-GCM, con un valor aleatorio distinto cada vez). Cada
dato queda atado a su tabla, su columna y su registro: copiarlo a otra fila se
detecta al descifrar.

Los módulos no cifran a mano: declaran un `EncryptedText` en su modelo.
"""

import hashlib
import hmac
import secrets
import uuid
from collections.abc import Callable
from typing import Any, ClassVar, overload

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from common import tenancy
from common.constants import ORIGIN_KEY_ROTATION, STATUS_INACTIVE
from common.models import EncryptionKey

KEY_BYTES = 32
NONCE_BYTES = 12
# Primer byte de todo dato cifrado. Permite cambiar de formato sin ambigüedad.
FORMAT_VERSION = b"\x01"

# Candado de transacción para que dos procesos no creen la primera llave a la vez.
_KEY_CREATION_LOCK = 7_316_001


class DecryptionError(Exception):
    """El dato no se pudo descifrar: llave equivocada o dato alterado."""


def _derive(purpose: bytes) -> bytes:
    """Deriva de la llave maestra una llave distinta para cada uso."""
    return HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=purpose).derive(
        settings.MASTER_KEY
    )


def _first_layer_key() -> bytes:
    return _derive(b"companion/primera-capa")


def _wrapping_key() -> bytes:
    return _derive(b"companion/envoltura-llave-rotacion")


def _fingerprint_key() -> bytes:
    return _derive(b"companion/huella")


def _seal(key: bytes, plaintext: bytes, associated_data: bytes) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, associated_data)


def _open(key: bytes, sealed: bytes, associated_data: bytes) -> bytes:
    nonce, ciphertext = sealed[:NONCE_BYTES], sealed[NONCE_BYTES:]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, associated_data)
    except InvalidTag as error:
        raise DecryptionError(
            "El dato cifrado no corresponde a su llave o fue alterado."
        ) from error


# --- Llaves de rotación -------------------------------------------------------

# Una llave de rotación nunca cambia después de creada, así que se puede
# recordar ya abierta mientras viva el proceso.
_unwrapped_keys: dict[uuid.UUID, bytes] = {}


def _unwrap(key: EncryptionKey) -> bytes:
    cached = _unwrapped_keys.get(key.id)
    if cached is None:
        cached = _open(_wrapping_key(), bytes(key.wrapped_key), key.id.bytes)
        _unwrapped_keys[key.id] = cached
    return cached


def rotation_key(key_id: uuid.UUID) -> bytes:
    """Llave de rotación ya abierta. Sirve aunque esté retirada."""
    cached = _unwrapped_keys.get(key_id)
    if cached is not None:
        return cached
    return _unwrap(EncryptionKey.all_objects.get(pk=key_id))


def create_key() -> EncryptionKey:
    """Crea una llave de rotación nueva y la deja como la vigente más reciente."""
    last = EncryptionKey.all_objects.order_by("-number").first()
    key_id = uuid.uuid7()
    wrapped = _seal(_wrapping_key(), secrets.token_bytes(KEY_BYTES), key_id.bytes)
    key: EncryptionKey = EncryptionKey.all_objects.create(
        id=key_id,
        number=(last.number + 1) if last else 1,
        wrapped_key=wrapped,
        activated_at=timezone.now(),
    )
    return key


def current_key() -> EncryptionKey:
    """La llave de rotación vigente. Si todavía no existe ninguna, la crea."""
    key: EncryptionKey | None = EncryptionKey.objects.order_by("-number").first()
    if key is not None:
        return key
    with transaction.atomic(), transaction.get_connection().cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_KEY_CREATION_LOCK])
        key = EncryptionKey.objects.order_by("-number").first()
        return key if key is not None else create_key()


def retire_key(key: EncryptionKey) -> None:
    """Retira una llave. No se borra: sin ella no se leería la bitácora antigua."""
    key.retired_at = timezone.now()
    key.status_id = STATUS_INACTIVE
    key.save(update_fields=["retired_at", "status_id"])


# --- Cifrado de un dato -------------------------------------------------------


def _associated_data(table: str, column: str, record_id: uuid.UUID) -> bytes:
    return f"{table}|{column}|{record_id}".encode()


def encrypt(
    plaintext: str, *, key: EncryptionKey, table: str, column: str, record_id: uuid.UUID
) -> bytes:
    associated_data = _associated_data(table, column, record_id)
    first_layer = _seal(_first_layer_key(), plaintext.encode("utf-8"), associated_data)
    return FORMAT_VERSION + _seal(_unwrap(key), first_layer, associated_data)


def decrypt(
    sealed: bytes, *, key_id: uuid.UUID, table: str, column: str, record_id: uuid.UUID
) -> str:
    if sealed[:1] != FORMAT_VERSION:
        raise DecryptionError("Formato de dato cifrado desconocido.")
    associated_data = _associated_data(table, column, record_id)
    first_layer = _open(rotation_key(key_id), sealed[1:], associated_data)
    return _open(_first_layer_key(), first_layer, associated_data).decode("utf-8")


def fingerprint(value: str, *, table: str, column: str) -> bytes:
    """Huella para comparar por igualdad sin descifrar.

    Se calcula con la llave maestra, así que no cambia al rotar. Solo sirve
    para el valor exacto: no permite buscar por una parte del dato.
    """
    message = f"{table}|{column}|{value}".encode()
    return hmac.new(_fingerprint_key(), message, hashlib.sha256).digest()


# --- Normalizadores -----------------------------------------------------------


def normalize_email(value: str) -> str:
    return value.strip().lower()


MEXICO_CODE = "52"
NATIONAL_PHONE_DIGITS = 10


def normalize_phone(value: str) -> str:
    """Deja el teléfono en formato E.164: un `+` y solo dígitos.

    Diez dígitos sin `+` son un número de México capturado sin lada
    internacional. Lo que ya trae `+` se respeta: puede ser de otro país.
    """
    digits = "".join(character for character in value if character.isdigit())
    if not digits:
        return ""
    if "+" not in value and len(digits) == NATIONAL_PHONE_DIGITS:
        digits = f"{MEXICO_CODE}{digits}"
    return f"+{digits}"


def lacks_country_code(phone: str) -> bool:
    """Si un teléfono ya guardado parece de México sin su lada (`+5512345678`).

    Así los dejaba la API antes de agregar `+52`. No es una certeza: hay países
    cuyos números completos también suman diez dígitos.
    """
    return phone.startswith("+") and len(phone) == NATIONAL_PHONE_DIGITS + 1


def column_of(model: type[models.Model], field_name: str) -> str:
    """Columna de la base que corresponde a un campo del modelo."""
    field = model._meta.get_field(field_name)
    if not isinstance(field, models.Field):
        raise TypeError(f"'{field_name}' no es una columna de {model.__name__}.")
    return str(field.column)


# --- Campo cifrado de un modelo ----------------------------------------------


def _binding_table(model: type[models.Model]) -> str:
    """La tabla a la que se atan los datos cifrados de `model`."""
    owner: str | None = getattr(model, "encryption_owner_table", None)
    return owner or str(model._meta.db_table)


def _binding(instance: models.Model) -> tuple[str, uuid.UUID]:
    """Tabla y registro a los que se ata un dato cifrado de `instance`."""
    field: str = getattr(instance, "encryption_owner_field", "pk")
    record_id: uuid.UUID = getattr(instance, field)
    return _binding_table(type(instance)), record_id


class EncryptedText:
    """Dato sensible de un modelo.

    Se declara junto a su columna `<dato>_cifrado` (y, si se busca por él o
    debe ser único, su columna `<dato>_huella`). El modelo debe heredar de
    `EncryptedModelMixin`, que cifra al guardar.

        phone_encrypted = models.BinaryField(db_column="telefono_cifrado", null=True)
        phone_fingerprint = models.BinaryField(db_column="telefono_huella", null=True)
        phone = EncryptedText("phone_encrypted", fingerprint="phone_fingerprint",
                              normalize=normalize_phone)
    """

    def __init__(
        self,
        storage: str,
        *,
        fingerprint: str | None = None,
        normalize: Callable[[str], str] = str.strip,
    ) -> None:
        self.storage = storage
        self.fingerprint_storage = fingerprint
        self.normalize = normalize
        self.name = ""
        self.model: type[models.Model] | None = None

    def __set_name__(self, owner: type[models.Model], name: str) -> None:
        self.name = name
        self.model = owner
        registry: list[EncryptedText] = owner.__dict__.get("_encrypted_texts", [])
        if "_encrypted_texts" not in owner.__dict__:
            owner._encrypted_texts = registry  # type: ignore[attr-defined]
        registry.append(self)

    @property
    def _cache(self) -> str:
        return f"_plain_{self.name}"

    def _column(self, instance: models.Model, field_name: str) -> str:
        return column_of(type(instance), field_name)

    @overload
    def __get__(self, instance: None, owner: type[models.Model]) -> EncryptedText: ...
    @overload
    def __get__(self, instance: models.Model, owner: type[models.Model]) -> str | None: ...
    def __get__(
        self, instance: models.Model | None, owner: type[models.Model]
    ) -> EncryptedText | str | None:
        if instance is None:
            return self
        if self._cache in instance.__dict__:
            cached: str | None = instance.__dict__[self._cache]
            return cached
        sealed = getattr(instance, self.storage)
        if sealed is None:
            return None
        table, record_id = _binding(instance)
        plaintext = decrypt(
            bytes(sealed),
            key_id=instance.encryption_key_id,  # type: ignore[attr-defined]
            table=table,
            column=self._column(instance, self.storage),
            record_id=record_id,
        )
        instance.__dict__[self._cache] = plaintext
        return plaintext

    def __set__(self, instance: models.Model, value: str | None) -> None:
        normalized = self.normalize(value) if value else ""
        instance.__dict__[self._cache] = normalized or None

    def fingerprint_of(self, value: str) -> bytes:
        """Huella de `value` para buscar por igualdad: `filter(phone_fingerprint=...)`."""
        if self.model is None or self.fingerprint_storage is None:
            raise TypeError(f"El dato cifrado '{self.name}' no tiene huella de búsqueda.")
        column = column_of(self.model, self.fingerprint_storage)
        return fingerprint(self.normalize(value), table=_binding_table(self.model), column=column)

    def seal(self, instance: models.Model, key: EncryptionKey) -> None:
        """Vuelve a cifrar el dato de `instance` con `key`."""
        plaintext = self.__get__(instance, type(instance))
        if plaintext is None:
            setattr(instance, self.storage, None)
        else:
            table, record_id = _binding(instance)
            setattr(
                instance,
                self.storage,
                encrypt(
                    plaintext,
                    key=key,
                    table=table,
                    column=self._column(instance, self.storage),
                    record_id=record_id,
                ),
            )
        if self.fingerprint_storage is not None:
            setattr(
                instance,
                self.fingerprint_storage,
                None if plaintext is None else self.fingerprint_of(plaintext),
            )

    @property
    def stored_fields(self) -> list[str]:
        fields = [self.storage]
        if self.fingerprint_storage is not None:
            fields.append(self.fingerprint_storage)
        return fields


class EncryptedModelMixin(models.Model):
    """Modelo con datos sensibles. Lleva `id_llave_cifrado_fk` y cifra al guardar.

    Todos los datos sensibles de un registro se cifran con la misma llave de
    rotación, la que indica `encryption_key_id`.
    """

    encryption_key_id = models.UUIDField(db_column="id_llave_cifrado_fk", null=True, editable=False)

    # A qué registro se ata cada dato cifrado: por omisión, a la propia fila. Un
    # modelo que guarda lo sensible de otro, como el contacto de un cliente, lo ata
    # a su dueño: la tabla del dueño y el campo que lleva su llave.
    encryption_owner_table: ClassVar[str | None] = None
    encryption_owner_field: ClassVar[str] = "pk"

    _encrypted_texts: ClassVar[list[EncryptedText]]

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        sealed_fields = self.seal()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = list({*update_fields, *sealed_fields})
        super().save(*args, **kwargs)

    @classmethod
    def encrypted_texts(cls) -> list[EncryptedText]:
        return list(cls.__dict__.get("_encrypted_texts", []))

    def seal(self, key: EncryptionKey | None = None) -> list[str]:
        """Cifra todos los datos sensibles con `key` (la vigente, si no se indica).

        Devuelve los campos que cambiaron, para guardarlos.
        """
        texts = self.encrypted_texts()
        # Se leen todos antes de cambiar de llave: descifrar necesita la anterior.
        has_data = any(text.__get__(self, type(self)) is not None for text in texts)
        active_key = (key or current_key()) if has_data else None
        changed = ["encryption_key_id"]
        for text in texts:
            if active_key is not None:
                text.seal(self, active_key)
            changed.extend(text.stored_fields)
        self.encryption_key_id = active_key.id if active_key else None
        return changed


# --- Rotación -----------------------------------------------------------------


def encrypted_models() -> list[type[EncryptedModelMixin]]:
    """Todos los modelos con datos sensibles, que la rotación debe recorrer."""
    from django.apps import apps

    return [
        model
        for model in apps.get_models()
        if issubclass(model, EncryptedModelMixin) and model.encrypted_texts()
    ]


def reencrypt_batch(
    model: type[EncryptedModelMixin], new_key: EncryptionKey, batch_size: int
) -> int:
    """Descifra y vuelve a cifrar con `new_key` un lote de registros de `model`.

    Toma solo registros que todavía apuntan a una llave anterior, así que se
    puede interrumpir y repetir. Devuelve cuántos procesó; cero significa que
    ya no queda ninguno a la vista de esta transacción.

    Debe correr con el origen "rotación de llaves", para que la base no lo
    cuente como un cambio del negocio.
    """
    if tenancy.current().origin != ORIGIN_KEY_ROTATION:
        raise RuntimeError("La rotación debe correr con el origen de rotación de llaves.")
    manager = model.all_objects  # type: ignore[attr-defined]
    batch = list(
        manager.select_for_update()
        .filter(encryption_key_id__isnull=False)
        .exclude(encryption_key_id=new_key.id)
        .order_by("pk")[:batch_size]
    )
    for instance in batch:
        changed = instance.seal(new_key)
        # Se guarda sin pasar por save(): ya quedó cifrado con la llave nueva.
        models.Model.save(instance, update_fields=changed)
    return len(batch)


def is_tenant_model(model: type[models.Model]) -> bool:
    return any(field.name == "tenant_id" for field in model._meta.get_fields())
