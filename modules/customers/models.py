"""Modelos del módulo `customers`.

Clientes del negocio. Su teléfono y su correo van cifrados en una tabla aparte,
que nunca baja a los dispositivos.
"""

from typing import Any

from django.db import models

from common.encryption import (
    EncryptedModelMixin,
    EncryptedText,
    normalize_email,
    normalize_phone,
)
from common.models import TenantModel, primary_key


class Customer(TenantModel):
    """Cliente. No lleva RFC ni datos fiscales.

    Su teléfono y su correo se leen y se asignan aquí (`customer.phone`), pero se
    guardan en `CustomerContact`.
    """

    id = primary_key("cliente")
    name = models.CharField(db_column="nombre", max_length=150)
    accepts_whatsapp = models.BooleanField(db_column="acepta_whatsapp", default=False)
    accepted_whatsapp_at = models.DateTimeField(
        db_column="acepto_whatsapp_en", null=True, blank=True, editable=False
    )
    # Solo un cliente con el crédito activo puede recibirlo. Límite 0: sin límite.
    credit_enabled = models.BooleanField(db_column="credito_activo", default=False)
    credit_limit = models.DecimalField(
        db_column="limite_credito", max_digits=14, decimal_places=2, default=0
    )
    # Tasa fija sobre el total de cada crédito del cliente: 0 o de 2 a 30 %.
    credit_rate = models.DecimalField(
        db_column="tasa_credito", max_digits=5, decimal_places=2, default=0
    )
    # Un cliente VIP recibe su descuento en las partidas que no traen uno propio.
    is_vip = models.BooleanField(db_column="es_vip", default=False)
    discount_rate = models.DecimalField(
        db_column="porcentaje_descuento", max_digits=5, decimal_places=2, default=0
    )
    notes = models.TextField(db_column="notas", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "ope_cliente"
        ordering = ("name",)

    @property
    def phone(self) -> str | None:
        return self._contact_value("phone")

    @phone.setter
    def phone(self, value: str | None) -> None:
        self._pending_contact()["phone"] = value

    @property
    def email(self) -> str | None:
        return self._contact_value("email")

    @email.setter
    def email(self, value: str | None) -> None:
        self._pending_contact()["email"] = value

    def _pending_contact(self) -> dict[str, str | None]:
        pending: dict[str, str | None] = self.__dict__.setdefault("_contact_changes", {})
        return pending

    def _contact(self) -> CustomerContact | None:
        try:
            contact: CustomerContact = self.contact
        except CustomerContact.DoesNotExist:
            return None
        return contact

    def _contact_value(self, name: str) -> str | None:
        pending = self.__dict__.get("_contact_changes", {})
        if name in pending:
            value: str | None = pending[name]
            return value
        contact = self._contact()
        return getattr(contact, name) if contact else None

    def save(self, *args: Any, **kwargs: Any) -> None:
        super().save(*args, **kwargs)
        changes = self.__dict__.pop("_contact_changes", None)
        if not changes:
            return
        contact = self._contact() or CustomerContact(customer=self)
        for name, value in changes.items():
            setattr(contact, name, value)
        contact.save()


class CustomerContact(EncryptedModelMixin, TenantModel):
    """Teléfono y correo de un cliente, cifrados. Nunca bajan a los dispositivos:
    se piden a la API, con conexión y con permiso."""

    # Lo cifrado se ata al cliente: así sigue valiendo lo que se cifró cuando vivía
    # en su tabla, y copiarlo a otro cliente se detecta al descifrar.
    encryption_owner_table = "ope_cliente"
    encryption_owner_field = "customer_id"

    id = primary_key("cliente_contacto")
    customer = models.OneToOneField(
        Customer, on_delete=models.DO_NOTHING, db_column="id_cliente_fk", related_name="contact"
    )
    phone_encrypted = models.BinaryField(db_column="telefono_cifrado", null=True, editable=False)
    phone_fingerprint = models.BinaryField(db_column="telefono_huella", null=True, editable=False)
    phone = EncryptedText(
        "phone_encrypted", fingerprint="phone_fingerprint", normalize=normalize_phone
    )
    email_encrypted = models.BinaryField(db_column="correo_cifrado", null=True, editable=False)
    email_fingerprint = models.BinaryField(db_column="correo_huella", null=True, editable=False)
    email = EncryptedText(
        "email_encrypted", fingerprint="email_fingerprint", normalize=normalize_email
    )

    class Meta(TenantModel.Meta):
        db_table = "ope_cliente_contacto"
