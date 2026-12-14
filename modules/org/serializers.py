"""Serializadores del módulo `org`."""

from typing import Any

from rest_framework import serializers

from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.org import services
from modules.org.models import Branch, Business, StoredFile


class BusinessSerializer(BaseSerializer[Business]):
    class Meta:
        model = Business
        fields = (
            *COMMON_FIELDS,
            "name",
            "business_type_id",
            "currency_id",
            "time_zone_id",
            "logo_url",
            "phone",
            "address",
        )
        read_only_fields = ("currency_id",)


class BranchSerializer(BaseSerializer[Branch]):
    class Meta:
        model = Branch
        fields = (*COMMON_FIELDS, "name", "code", "address", "phone", "time_zone_id")


class FileUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()


class StoredFileSerializer(serializers.ModelSerializer[StoredFile]):
    """Una imagen ya guardada. `url` es lo que se asigna al producto, al perfil o al negocio."""

    url = serializers.SerializerMethodField()
    content_type = serializers.SerializerMethodField()

    class Meta:
        model = StoredFile
        fields = ("id", "url", "content_type", "size")

    def get_url(self, stored: StoredFile) -> str:
        return services.image_url(stored)

    def get_content_type(self, stored: StoredFile) -> str:
        return services.image_content_type(stored)


class PropertySerializer(serializers.Serializer[Any]):
    key = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True, allow_null=True)
    data_type_id = serializers.IntegerField(read_only=True)
    value = serializers.CharField(max_length=200)
    is_default = serializers.BooleanField(read_only=True)
