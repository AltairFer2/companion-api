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


# --- Importación desde un archivo -------------------------------------------------


class ImportRequestSerializer(serializers.Serializer[Any]):
    file = serializers.FileField(help_text="Archivo .xlsx o .csv; la primera fila son los títulos.")
    mapping = serializers.JSONField(
        binary=True,
        required=False,
        help_text=(
            'Qué columna trae cada campo, como {"name": "Descripción"}. '
            "Sin ella, se reconocen por su título."
        ),
    )
    confirm = serializers.BooleanField(
        default=False, help_text="Sin confirmar solo se revisa: nada se guarda."
    )
    overrides = serializers.JSONField(
        binary=True,
        required=False,
        help_text=(
            'Correcciones por número de fila, como {"9": {"price": "35"}}. '
            "Una cadena vacía quita el dato de la fila."
        ),
    )

    def validate_mapping(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict) or not all(
            isinstance(column, str | None) for column in value.values()
        ):
            raise serializers.ValidationError("Debe ser un objeto de campo a columna.")
        return value


class ImportChoiceSerializer(serializers.Serializer[Any]):
    value = serializers.CharField()
    name = serializers.CharField()


class ImportFieldSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    title = serializers.CharField()
    is_required = serializers.BooleanField()
    input = serializers.ChoiceField(
        choices=("text", "decimal", "choice"), help_text="Cómo se corrige en la tabla."
    )
    editable = serializers.BooleanField(help_text="Si se puede corregir en la tabla.")
    choices = ImportChoiceSerializer(many=True, help_text="Opciones de un campo `choice`.")


class ImportRowSerializer(serializers.Serializer[Any]):
    row = serializers.IntegerField(help_text="Número de fila en el archivo.")
    action = serializers.ChoiceField(choices=("created", "updated", "failed"))
    title = serializers.CharField(help_text="Nombre del registro, para reconocer la fila.")
    message = serializers.CharField(allow_blank=True)
    values = serializers.DictField(
        child=serializers.CharField(),
        help_text="Lo que se tomó de la fila, ya corregido, por campo.",
    )


class ImportTotalsSerializer(serializers.Serializer[Any]):
    created = serializers.IntegerField()
    updated = serializers.IntegerField()
    failed = serializers.IntegerField()


class ImportReportSerializer(serializers.Serializer[Any]):
    available_fields = ImportFieldSerializer(many=True)
    columns = serializers.ListField(child=serializers.CharField())
    mapping = serializers.DictField(child=serializers.CharField(allow_null=True))
    missing_fields = serializers.ListField(
        child=serializers.CharField(),
        help_text="Campos obligatorios sin columna; hasta elegirla no se revisa ninguna fila.",
    )
    rows = ImportRowSerializer(many=True)
    totals = ImportTotalsSerializer()
    applied = serializers.BooleanField(help_text="Si se guardó o solo se revisó.")
