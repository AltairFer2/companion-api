"""Forma de lo que el módulo `sync` recibe y entrega."""

from typing import Any

from django.conf import settings
from rest_framework import serializers

from common import idempotency
from modules.sync import services

# Postgres no admite nombres de tabla más largos.
TABLE_NAME_LENGTH = 63


class SyncTokenSerializer(serializers.Serializer[Any]):
    token = serializers.CharField()
    expires_at = serializers.DateTimeField()
    endpoint = serializers.CharField()


class UploadOperationSerializer(serializers.Serializer[Any]):
    """Un cambio hecho sin conexión. `payload` lleva los mismos campos que la API
    recibe para ese recurso; al editar, también la `version` que la app conoce. Al
    inactivar solo cuenta esa `version`: si se manda y ya no es la vigente, se rechaza."""

    key = serializers.CharField(max_length=idempotency.MAX_KEY_LENGTH)
    table = serializers.CharField(max_length=TABLE_NAME_LENGTH)
    action = serializers.ChoiceField(choices=tuple(services.VIEWSET_ACTIONS))
    id = serializers.UUIDField()
    payload = serializers.DictField(required=False, default=dict)


class UploadRequestSerializer(serializers.Serializer[Any]):
    operations = serializers.ListField(
        child=UploadOperationSerializer(), min_length=1, max_length=settings.SYNC_MAX_OPERATIONS
    )


class UploadResultSerializer(serializers.Serializer[Any]):
    """Qué pasó con un cambio. Si se rechazó, `error` trae el motivo con la forma
    de error de la API y, si otra persona lo cambió antes, `current` dice cómo
    quedó guardado."""

    key = serializers.CharField()
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=(services.ACCEPTED, services.REJECTED))
    error = serializers.DictField(required=False)
    current = serializers.DictField(required=False)


class UploadResponseSerializer(serializers.Serializer[Any]):
    results = UploadResultSerializer(many=True)
