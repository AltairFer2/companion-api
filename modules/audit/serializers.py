"""Serializadores del módulo `audit`."""

from typing import Any

from rest_framework import serializers

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 25


class LogQuerySerializer(serializers.Serializer[Any]):
    """Filtros de la consulta de la bitácora."""

    table = serializers.RegexField(r"^[a-z_]+$", max_length=63, required=False)
    record_id = serializers.CharField(max_length=36, required=False)
    user_id = serializers.UUIDField(required=False)
    operation_type_id = serializers.IntegerField(min_value=1, required=False)
    since = serializers.DateTimeField(required=False)
    until = serializers.DateTimeField(required=False)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(
        min_value=1, max_value=MAX_PAGE_SIZE, default=DEFAULT_PAGE_SIZE
    )


class LogEntrySerializer(serializers.Serializer[Any]):
    """Un cambio, con el registro como estaba antes y como quedó después.

    `before` y `after` llevan las columnas con el nombre que tienen en la base.
    """

    operation_id = serializers.UUIDField()
    table = serializers.CharField()
    record_id = serializers.CharField(allow_null=True)
    operation_type_id = serializers.IntegerField()
    origin_id = serializers.IntegerField()
    user_id = serializers.UUIDField()
    user_name = serializers.CharField(allow_blank=True)
    device_id = serializers.UUIDField(allow_null=True)
    ip_address = serializers.CharField(allow_null=True)
    occurred_at = serializers.DateTimeField()
    before = serializers.DictField(allow_null=True)
    after = serializers.DictField(allow_null=True)


class LogPageSerializer(serializers.Serializer[Any]):
    count = serializers.IntegerField()
    results = LogEntrySerializer(many=True)
