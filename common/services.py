"""Servicio base de un recurso.

Las reglas de negocio viven en los servicios, no en las vistas ni en los
serializadores. Un servicio es además la API pública de su módulo: los demás
módulos lo llaman en lugar de importar sus modelos.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from django.core.exceptions import FieldDoesNotExist
from django.db import transaction

from common import events
from common.encryption import EncryptedText
from common.errors import NotFoundError, VersionConflictError
from common.models import AUDIT_FIELDS, BaseModel, PendingEvent


class BaseService[ModelT: BaseModel]:
    """Altas, cambios, inactivación y reactivación de un modelo.

    Cada operación corre en una transacción. Los cambios comprueban la versión con
    el registro bloqueado y antes de escribir: si otra persona lo modificó antes,
    gana lo ya guardado.
    """

    model: type[ModelT]

    def __init__(self, model: type[ModelT] | None = None) -> None:
        if model is not None:
            self.model = model

    def get(self, pk: uuid.UUID, *, include_inactive: bool = False) -> ModelT:
        manager = self.model.all_objects if include_inactive else self.model.objects
        instance: ModelT | None = manager.filter(pk=pk).first()
        if instance is None:
            raise NotFoundError()
        return instance

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> ModelT:
        # Un dato cifrado no es una columna: se asigna aparte y su modelo lo cifra al guardar.
        sensitive = {
            name for name in data if isinstance(getattr(self.model, name, None), EncryptedText)
        }
        instance = self.model(
            **{name: value for name, value in data.items() if name not in sensitive}
        )
        for name in sensitive:
            setattr(instance, name, data[name])
        instance.save(force_insert=True)
        return instance

    @transaction.atomic
    def update(
        self, instance: ModelT, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> ModelT:
        locked = self.lock(instance, expected_version=expected_version)
        for name, value in changes.items():
            setattr(locked, name, value)
        # Cada cambio aceptado sube la versión exactamente una vez, aunque no traiga
        # columnas propias (por ejemplo, solo las presentaciones de un producto):
        # guardar el estatus que ya tiene basta para que el disparador lo cuente.
        # La app encadena así sus guardados hechos sin conexión.
        locked.save(update_fields=self._stored_fields(changes) or ["status_id"])
        locked.refresh_from_db(fields=AUDIT_FIELDS)
        return locked

    def lock(self, instance: ModelT, *, expected_version: int | None = None) -> ModelT:
        """Bloquea el registro hasta que termine la transacción en curso y lo
        devuelve como está guardado. Con `expected_version`, falla si otra persona
        lo cambió antes: quien llama decide después con la versión ya comprobada."""
        locked: ModelT = self.model.all_objects.select_for_update().get(pk=instance.pk)
        if expected_version is not None and locked.version != expected_version:
            raise VersionConflictError()
        return locked

    @transaction.atomic
    def deactivate(self, instance: ModelT) -> ModelT:
        return instance.set_active(False)

    @transaction.atomic
    def reactivate(self, instance: ModelT) -> ModelT:
        return instance.set_active(True)

    def publish(
        self, event_type: str, source_id: uuid.UUID, payload: dict[str, Any]
    ) -> PendingEvent:
        return events.publish(event_type, source_id, payload)

    def _stored_fields(self, changes: Mapping[str, Any]) -> list[str]:
        """De los datos cambiados, los que son columnas. Un dato cifrado no lo es:
        su modelo agrega sus propias columnas al guardar."""
        fields = []
        for name in changes:
            try:
                fields.append(self.model._meta.get_field(name).name)
            except FieldDoesNotExist:
                continue
        return fields
