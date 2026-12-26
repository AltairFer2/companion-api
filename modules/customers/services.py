"""API pública del módulo `customers`."""

import contextlib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from common import imports
from common.encryption import lacks_country_code
from common.errors import NotFoundError
from common.services import BaseService
from modules.customers.models import Customer, CustomerContact
from modules.customers.permissions import CONFIGURE_CREDIT

SENSITIVE_FIELDS = ("phone", "email")


class CustomerService(BaseService[Customer]):
    """Clientes. Guarda cuándo aceptó recibir sus tickets por WhatsApp."""

    model = Customer

    @staticmethod
    def _consent_changes(accepts: bool | None, previous: bool) -> dict[str, Any]:
        if accepts is None or accepts == previous:
            return {}
        return {"accepted_whatsapp_at": timezone.now() if accepts else None}

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Customer:
        fields = dict(data)
        fields.update(self._consent_changes(fields.get("accepts_whatsapp"), previous=False))
        return super().create(fields)

    @transaction.atomic
    def update(
        self, instance: Customer, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Customer:
        fields = dict(changes)
        fields.update(
            self._consent_changes(fields.get("accepts_whatsapp"), instance.accepts_whatsapp)
        )
        return super().update(instance, fields, expected_version=expected_version)


def with_phone(queryset: QuerySet[Customer], phone: str) -> QuerySet[Customer]:
    """Clientes con ese teléfono exacto. Se compara por huella, sin descifrar."""
    return queryset.filter(contact__phone_fingerprint=CustomerContact.phone.fingerprint_of(phone))


def ensure_customer(customer_id: uuid.UUID) -> None:
    """Comprueba que el cliente sea del negocio de la transacción y esté activo."""
    if not Customer.objects.filter(pk=customer_id).exists():
        raise NotFoundError("El cliente no existe.")


def customer_names(customer_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(Customer.all_objects.filter(pk__in=customer_ids).values_list("id", "name"))


@dataclass(frozen=True)
class WhatsAppContact:
    """A quién se le manda un ticket. El teléfono no aparece al imprimirlo."""

    name: str
    accepts: bool
    phone: str | None = field(repr=False)


def whatsapp_contact(customer_id: uuid.UUID) -> WhatsAppContact:
    """Teléfono y consentimiento vigentes del cliente del negocio de la transacción."""
    customer: Customer | None = Customer.all_objects.filter(pk=customer_id).first()
    if customer is None:
        raise NotFoundError("El cliente no existe.")
    return WhatsAppContact(customer.name, customer.accepts_whatsapp, customer.phone)


@dataclass(frozen=True)
class PhoneReview:
    reviewed: int
    without_country_code: int


@transaction.atomic
def review_phone_codes(*, fix: bool = False) -> PhoneReview:
    """Cuenta los teléfonos guardados sin lada internacional en el negocio de la
    transacción. Solo con `fix` les agrega la de México."""
    contacts = CustomerContact.all_objects.filter(phone_encrypted__isnull=False).order_by("pk")
    if fix:
        contacts = contacts.select_for_update()
    reviewed = found = 0
    for contact in contacts:
        reviewed += 1
        phone = contact.phone
        if not lacks_country_code(phone):
            continue
        found += 1
        if fix:
            contact.phone = phone.removeprefix("+")
            contact.save()
    return PhoneReview(reviewed, found)


# Valor de cada dato de crédito y de VIP en un cliente nuevo.
CREDIT_DEFAULTS: dict[str, Any] = {
    "credit_enabled": False,
    "credit_limit": Decimal(0),
    "credit_rate": Decimal(0),
    "is_vip": False,
    "discount_rate": Decimal(0),
}


def ensure_can_configure_credit(
    principal: Any, data: Mapping[str, Any], current: Customer | None
) -> None:
    """Solo quien tiene el permiso cambia el crédito, la tasa, el VIP y el descuento."""
    changed = any(
        name in data and data[name] != (getattr(current, name) if current else default)
        for name, default in CREDIT_DEFAULTS.items()
    )
    if changed and not principal.can(CONFIGURE_CREDIT):
        raise PermissionDenied(
            "No tienes permiso para cambiar el crédito, la tasa ni el descuento del cliente."
        )


@dataclass(frozen=True)
class CreditSettings:
    """Lo que necesita saber quien otorga un crédito. Límite 0: sin límite; tasa 0: sin tasa."""

    name: str
    enabled: bool
    limit: Decimal
    rate: Decimal


def credit_settings(customer_id: uuid.UUID) -> CreditSettings:
    """Crédito del cliente activo del negocio de la transacción."""
    customer: Customer | None = Customer.objects.filter(pk=customer_id).first()
    if customer is None:
        raise NotFoundError("El cliente no existe.")
    return CreditSettings(
        name=customer.name,
        enabled=customer.credit_enabled,
        limit=customer.credit_limit,
        rate=customer.credit_rate,
    )


def ensure_can_charge_rate(principal: Any, customer_id: uuid.UUID, rate: Decimal) -> None:
    """La tasa de un cliente la decide quien configura su crédito: los demás cobran
    con la que el cliente ya tiene."""
    if rate != credit_settings(customer_id).rate and not principal.can(CONFIGURE_CREDIT):
        raise PermissionDenied(
            "No tienes permiso para cambiar la tasa del crédito: se aplica la del cliente."
        )


def credit_accounts() -> QuerySet[Customer]:
    """Clientes activos con el crédito activo, deban o no. Para la cartera de crédito."""
    return Customer.objects.filter(credit_enabled=True).order_by("name")


def vip_discount(customer_id: uuid.UUID) -> Decimal:
    """Porcentaje de descuento del cliente si es VIP; 0 si no lo es."""
    values = Customer.objects.filter(pk=customer_id).values_list("is_vip", "discount_rate").first()
    if values is None:
        raise NotFoundError("El cliente no existe.")
    is_vip, rate = values
    return rate if is_vip else Decimal(0)


# --- Importación de clientes desde otro sistema ------------------------------------

CUSTOMER_IMPORT_FIELDS = (
    imports.ImportField(
        "name",
        "Nombre",
        ("cliente", "nombre del cliente", "nombre completo", "razon social", "name", "customer"),
        required=True,
    ),
    imports.ImportField(
        "phone", "Teléfono", ("tel", "celular", "movil", "whatsapp", "phone", "telefono 1")
    ),
    imports.ImportField("email", "Correo", ("email", "e mail", "correo electronico", "mail")),
    imports.ImportField(
        "credit_limit",
        "Límite de crédito",
        ("limite credito", "limite de credito", "credito", "credit limit", "limite"),
        input=imports.INPUT_DECIMAL,
    ),
    imports.ImportField("notes", "Notas", ("comentarios", "observaciones", "notes")),
)


def find_imported_customer(values: Mapping[str, str]) -> Customer | None:
    """El cliente que ya existe: el de ese teléfono o, si no trae teléfono, el del mismo nombre."""
    queryset = Customer.objects.order_by("pk")
    if values.get("phone"):
        found: Customer | None = with_phone(queryset, values["phone"]).first()
        return found
    customer: Customer | None = queryset.filter(name__iexact=values.get("name", "")).first()
    return customer


def imported_customer_payload(values: Mapping[str, str], _: Customer | None) -> dict[str, Any]:
    """El cuerpo que valida el serializador del cliente. Un límite mayor que cero activa
    su crédito, y para eso hace falta el permiso de configurar el crédito."""
    payload: dict[str, Any] = {
        key: values[key] for key in ("name", "phone", "email", "notes") if key in values
    }
    if "credit_limit" in values:
        limit = imports.parse_number(values["credit_limit"])
        payload["credit_limit"] = limit
        # Si no es un número, el serializador lo dirá al validar el límite.
        with contextlib.suppress(ArithmeticError):
            payload["credit_enabled"] = Decimal(limit) > 0
    return payload


CUSTOMER_IMPORTER = imports.Importer[Customer](
    fields=CUSTOMER_IMPORT_FIELDS,
    find_existing=find_imported_customer,
    to_payload=imported_customer_payload,
)
