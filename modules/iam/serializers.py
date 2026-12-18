"""Serializadores del módulo `iam`."""

from typing import Any

from django.core.validators import RegexValidator
from rest_framework import serializers

from common.constants import PLATFORM_IDS
from common.serializers import COMMON_FIELDS, BaseSerializer
from modules.iam.models import Device, Invitation, Membership, Role
from modules.iam.services import role_permission_keys

# --- Sesión ---------------------------------------------------------------------


class BusinessRegistrationSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150)
    business_type_id = serializers.IntegerField(min_value=1)
    time_zone_id = serializers.IntegerField(min_value=1, default=1)


class ExchangeSerializer(serializers.Serializer[Any]):
    id_token = serializers.CharField()
    tenant_id = serializers.UUIDField(required=False)
    business = BusinessRegistrationSerializer(required=False)
    device_id = serializers.UUIDField(required=False)
    device_credential = serializers.CharField(required=False, allow_blank=True, default="")


class RefreshSerializer(serializers.Serializer[Any]):
    refresh_token = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        help_text="No se envía cuando la sesión viaja por cookie.",
    )


class DeviceAttachSerializer(serializers.Serializer[Any]):
    device_id = serializers.UUIDField()
    device_credential = serializers.CharField()


class PinLoginSerializer(serializers.Serializer[Any]):
    device_id = serializers.UUIDField()
    device_credential = serializers.CharField()
    user_id = serializers.UUIDField()
    pin = serializers.CharField(max_length=8)


class PinSetSerializer(serializers.Serializer[Any]):
    user_id = serializers.UUIDField()
    device_id = serializers.UUIDField()
    pin = serializers.CharField(max_length=8)


class NamedReferenceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()


class SessionUserSerializer(NamedReferenceSerializer):
    email = serializers.CharField(allow_null=True)
    photo_url = serializers.CharField(allow_null=True)
    cover_url = serializers.CharField(allow_null=True)
    icon = serializers.CharField(allow_null=True)
    theme_id = serializers.IntegerField()


class SessionBusinessSerializer(NamedReferenceSerializer):
    business_type_id = serializers.IntegerField()
    time_zone_id = serializers.IntegerField()
    logo_url = serializers.CharField(allow_null=True)


class ProfileSerializer(serializers.Serializer[Any]):
    """Lo que una persona puede cambiar de su propio perfil."""

    name = serializers.CharField(max_length=150)
    photo_url = serializers.CharField(max_length=500, allow_null=True)
    cover_url = serializers.CharField(max_length=500, allow_null=True)
    icon = serializers.CharField(
        max_length=40,
        allow_null=True,
        validators=[RegexValidator(r"^[a-z0-9-]+$", "Ese icono no existe.")],
    )
    theme_id = serializers.IntegerField(min_value=1)


class SessionDeviceSerializer(NamedReferenceSerializer):
    series = serializers.CharField()
    branch_id = serializers.UUIDField()


class SessionSummarySerializer(serializers.Serializer[Any]):
    """Lo que la app necesita saber de la sesión: quién, dónde y qué puede hacer."""

    user = SessionUserSerializer()
    business = SessionBusinessSerializer()
    role = NamedReferenceSerializer()
    is_owner = serializers.BooleanField()
    permissions = serializers.ListField(child=serializers.CharField())
    all_branches = serializers.BooleanField()
    branches = NamedReferenceSerializer(many=True)
    device = SessionDeviceSerializer(allow_null=True)
    session_id = serializers.UUIDField()
    businesses = NamedReferenceSerializer(
        many=True, help_text="Todos los negocios a los que la persona puede entrar."
    )


class SwitchBusinessSerializer(serializers.Serializer[Any]):
    """A qué negocio pasa la sesión: uno al que ya pertenece o uno que registra."""

    tenant_id = serializers.UUIDField(required=False)
    business = BusinessRegistrationSerializer(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if ("tenant_id" in attrs) == ("business" in attrs):
            raise serializers.ValidationError("Indica el negocio al que entras o el que registras.")
        return attrs


class SessionGrantSerializer(serializers.Serializer[Any]):
    access_token = serializers.CharField()
    expires_in = serializers.IntegerField()
    refresh_token = serializers.CharField(
        allow_blank=True, help_text="Vacío cuando la sesión viaja por cookie."
    )
    summary = SessionSummarySerializer()


# --- Administración -------------------------------------------------------------


class RoleSerializer(BaseSerializer[Role]):
    permission_keys = serializers.ListField(
        child=serializers.CharField(), required=False, write_only=True
    )
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = (
            *COMMON_FIELDS,
            "name",
            "description",
            "is_system",
            "permission_keys",
            "permissions",
        )
        read_only_fields = ("is_system",)

    def get_permissions(self, role: Role) -> list[str]:
        return sorted(role_permission_keys(role.id))


class MemberSerializer(BaseSerializer[Membership]):
    """Una persona del negocio. Su correo solo se ve aquí, con permiso y conexión."""

    user_id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(source="user.name", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True, allow_null=True)
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects)
    role_name = serializers.CharField(source="role.name", read_only=True)
    branch_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, write_only=True
    )
    branches = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = (
            *COMMON_FIELDS,
            "user_id",
            "name",
            "email",
            "role",
            "role_name",
            "is_owner",
            "all_branches",
            "branch_ids",
            "branches",
            "joined_at",
        )
        read_only_fields = ("is_owner", "joined_at")

    def get_branches(self, membership: Membership) -> list[str]:
        return [str(link.branch_id) for link in membership.branches.all() if link.is_active]


class InvitationSerializer(BaseSerializer[Invitation]):
    email = serializers.EmailField()
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = Invitation
        fields = (
            *COMMON_FIELDS,
            "email",
            "role",
            "role_name",
            "branch_id",
            "expires_at",
            "accepted_at",
        )
        read_only_fields = ("expires_at", "accepted_at")


class DeviceSerializer(BaseSerializer[Device]):
    platform = serializers.ChoiceField(
        choices=sorted(PLATFORM_IDS), write_only=True, required=False
    )
    # La credencial se entrega una sola vez, al enrolar. Después no se puede leer.
    credential = serializers.SerializerMethodField()

    class Meta:
        model = Device
        fields = (
            *COMMON_FIELDS,
            "name",
            "branch_id",
            "platform",
            "platform_id",
            "series",
            "credential",
            "enrolled_at",
            "last_seen_at",
        )
        read_only_fields = ("platform_id", "enrolled_at", "last_seen_at")

    def get_credential(self, device: Device) -> str | None:
        return getattr(device, "plain_credential", None)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        platform = attrs.pop("platform", None)
        if platform is not None:
            attrs["platform_id"] = PLATFORM_IDS[platform]
        elif self.instance is None:
            raise serializers.ValidationError({"platform": "Indica la plataforma del dispositivo."})
        return attrs


class PermissionSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    module = serializers.CharField()
    resource = serializers.CharField()
    action = serializers.CharField()
    description = serializers.CharField()
