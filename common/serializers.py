"""Serializador base de un recurso."""

from typing import Any

from rest_framework import serializers

from common.models import BaseModel

# Campos comunes que todo recurso expone. Cada serializador los suma a los suyos.
COMMON_FIELDS = ("id", "version", "is_active", "created_at", "updated_at")


class BaseSerializer[ModelT: BaseModel](serializers.ModelSerializer[ModelT]):
    """Valida y presenta un recurso. No guarda: de eso se encarga su servicio.

    - `id` se puede enviar al crear (lo genera el dispositivo, incluso sin
      conexión) y no se puede cambiar después.
    - `version` se envía al editar para detectar que otra persona cambió el
      registro antes.
    """

    version = serializers.IntegerField(required=False, min_value=1)
    is_active = serializers.BooleanField(read_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is not None:
            attrs.pop("id", None)
        return attrs
