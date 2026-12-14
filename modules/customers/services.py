"""API pública del módulo `customers`."""

import uuid
from collections.abc import Mapping
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from common.errors import NotFoundError
from common.services import BaseService
from modules.customers.models import Customer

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
    return queryset.filter(phone_fingerprint=Customer.phone.fingerprint_of(phone))


def ensure_customer(customer_id: uuid.UUID) -> None:
    """Comprueba que el cliente sea del negocio de la transacción y esté activo."""
    if not Customer.objects.filter(pk=customer_id).exists():
        raise NotFoundError("El cliente no existe.")


def customer_names(customer_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(Customer.all_objects.filter(pk__in=customer_ids).values_list("id", "name"))
