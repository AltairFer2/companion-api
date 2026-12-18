"""Modelos del módulo `iam`.

Usuarios, pertenencia a un negocio, identidades de Firebase, invitaciones,
dispositivos, sesiones, roles, permisos y PIN de cajeros.
"""

from django.db import models

from common.constants import THEME_DARK
from common.encryption import EncryptedModelMixin, EncryptedText, normalize_email
from common.models import BaseModel, TenantModel, primary_key


class User(EncryptedModelMixin, BaseModel):
    """Una persona. Tabla global. Un cajero sin cuenta de Google no tiene correo."""

    id = primary_key("usuario")
    name = models.CharField(db_column="nombre", max_length=150)
    email_encrypted = models.BinaryField(db_column="correo_cifrado", null=True, editable=False)
    email_fingerprint = models.BinaryField(db_column="correo_huella", null=True, editable=False)
    email = EncryptedText(
        "email_encrypted", fingerprint="email_fingerprint", normalize=normalize_email
    )
    photo_url = models.CharField(db_column="url_foto", max_length=500, null=True, blank=True)
    cover_url = models.CharField(db_column="url_portada", max_length=500, null=True, blank=True)
    # Clave del icono que la app muestra cuando la persona no tiene foto.
    icon = models.CharField(db_column="icono_perfil", max_length=40, null=True, blank=True)
    theme_id = models.SmallIntegerField(db_column="id_tema_fk", default=THEME_DARK)

    class Meta(BaseModel.Meta):
        db_table = "sis_usuario"


class Identity(EncryptedModelMixin, BaseModel):
    """La cuenta de Firebase de una persona. Tabla global."""

    id = primary_key("identidad")
    user = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, db_column="id_usuario_fk", related_name="identities"
    )
    provider_id = models.SmallIntegerField(db_column="id_proveedor_identidad_fk")
    firebase_uid = models.CharField(db_column="uid_firebase", max_length=128)
    email_encrypted = models.BinaryField(db_column="correo_cifrado", null=True, editable=False)
    email = EncryptedText("email_encrypted", normalize=normalize_email)
    email_verified = models.BooleanField(db_column="correo_verificado")
    last_login_at = models.DateTimeField(db_column="ultimo_acceso_en", null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "sis_identidad"


class PermissionRecord(BaseModel):
    """Cada permiso que existe. Se carga desde lo que declara cada módulo."""

    id = primary_key("permiso")
    module_id = models.SmallIntegerField(db_column="id_modulo_fk")
    resource = models.CharField(db_column="recurso", max_length=60)
    action_id = models.SmallIntegerField(db_column="id_accion_fk")
    description = models.CharField(db_column="descripcion", max_length=200)

    class Meta(BaseModel.Meta):
        db_table = "sis_permiso"


class Role(TenantModel):
    """Regla de permisos de un negocio."""

    id = primary_key("rol")
    name = models.CharField(db_column="nombre", max_length=80)
    description = models.CharField(db_column="descripcion", max_length=200, null=True, blank=True)
    is_system = models.BooleanField(db_column="es_de_sistema", default=False)

    class Meta(TenantModel.Meta):
        db_table = "sis_rol"
        ordering = ("name",)


class RolePermission(TenantModel):
    """Permiso que otorga un rol. Quitarlo inactiva la fila."""

    id = primary_key("rol_permiso")
    role = models.ForeignKey(
        Role, on_delete=models.DO_NOTHING, db_column="id_rol_fk", related_name="grants"
    )
    permission = models.ForeignKey(
        PermissionRecord,
        on_delete=models.DO_NOTHING,
        db_column="id_permiso_fk",
        related_name="grants",
    )

    class Meta(TenantModel.Meta):
        db_table = "sis_rol_permiso"


class Membership(TenantModel):
    """Pertenencia de una persona a un negocio, con su rol. Inactiva: revocada."""

    id = primary_key("usuario_negocio")
    user = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, db_column="id_usuario_fk", related_name="memberships"
    )
    role = models.ForeignKey(
        Role, on_delete=models.DO_NOTHING, db_column="id_rol_fk", related_name="memberships"
    )
    is_owner = models.BooleanField(db_column="es_propietario", default=False)
    all_branches = models.BooleanField(db_column="todas_las_sucursales", default=True)
    joined_at = models.DateTimeField(db_column="ingreso_en")

    class Meta(TenantModel.Meta):
        db_table = "sis_usuario_negocio"
        ordering = ("joined_at",)


class MembershipBranch(TenantModel):
    """Sucursal a la que entra una persona, cuando no son todas."""

    id = primary_key("usuario_sucursal")
    membership = models.ForeignKey(
        Membership,
        on_delete=models.DO_NOTHING,
        db_column="id_usuario_negocio_fk",
        related_name="branches",
    )
    branch_id = models.UUIDField(db_column="id_sucursal_fk")

    class Meta(TenantModel.Meta):
        db_table = "sis_usuario_sucursal"


class Invitation(EncryptedModelMixin, TenantModel):
    """Invitación para entrar a un negocio. Del token solo se guarda su hash."""

    id = primary_key("invitacion")
    email_encrypted = models.BinaryField(db_column="correo_cifrado", editable=False)
    email_fingerprint = models.BinaryField(db_column="correo_huella", editable=False)
    email = EncryptedText(
        "email_encrypted", fingerprint="email_fingerprint", normalize=normalize_email
    )
    role = models.ForeignKey(
        Role, on_delete=models.DO_NOTHING, db_column="id_rol_fk", related_name="+"
    )
    branch_id = models.UUIDField(db_column="id_sucursal_fk", null=True, blank=True)
    token_hash = models.CharField(db_column="hash_token", max_length=64, editable=False)
    expires_at = models.DateTimeField(db_column="vence_en")
    accepted_at = models.DateTimeField(db_column="aceptada_en", null=True, blank=True)
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.DO_NOTHING,
        db_column="id_usuario_acepta_fk",
        related_name="+",
        null=True,
        blank=True,
    )

    class Meta(TenantModel.Meta):
        db_table = "sis_invitacion"
        ordering = ("-created_at",)


class Device(TenantModel):
    """Dispositivo enrolado por un administrador. Inactivo significa revocado."""

    # Credencial en claro. Solo existe en memoria, al enrolar, para entregarla una vez.
    plain_credential: str | None = None

    id = primary_key("dispositivo")
    branch_id = models.UUIDField(db_column="id_sucursal_fk")
    name = models.CharField(db_column="nombre", max_length=100)
    platform_id = models.SmallIntegerField(db_column="id_plataforma_fk")
    series = models.CharField(db_column="serie", max_length=10)
    enrolled_by = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, db_column="id_usuario_enrola_fk", related_name="+"
    )
    enrolled_at = models.DateTimeField(db_column="enrolado_en")
    last_seen_at = models.DateTimeField(db_column="ultima_conexion_en", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "sis_dispositivo"
        ordering = ("name",)


class DeviceCredential(TenantModel):
    """Hash de la credencial de un dispositivo. Tabla aparte porque el dispositivo
    baja a los dispositivos y un hash nunca debe bajar."""

    id = primary_key("dispositivo_credencial")
    device = models.OneToOneField(
        Device,
        on_delete=models.DO_NOTHING,
        db_column="id_dispositivo_fk",
        related_name="credential",
    )
    credential_hash = models.CharField(db_column="hash_credencial", max_length=64, editable=False)

    class Meta(TenantModel.Meta):
        db_table = "sis_dispositivo_credencial"


class Session(TenantModel):
    """Sesión abierta. Inactiva significa cerrada o revocada."""

    id = primary_key("sesion")
    user = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, db_column="id_usuario_fk", related_name="sessions"
    )
    device = models.ForeignKey(
        Device,
        on_delete=models.DO_NOTHING,
        db_column="id_dispositivo_fk",
        related_name="sessions",
        null=True,
        blank=True,
    )
    auth_method_id = models.SmallIntegerField(db_column="id_metodo_autenticacion_fk")
    refresh_token_hash = models.CharField(
        db_column="hash_token_renovacion", max_length=64, editable=False
    )
    expires_at = models.DateTimeField(db_column="vence_en")
    last_used_at = models.DateTimeField(db_column="ultimo_uso_en")

    class Meta(TenantModel.Meta):
        db_table = "sis_sesion"


class UserPin(TenantModel):
    """PIN de un cajero en un dispositivo. Solo el hash (argon2)."""

    id = primary_key("pin_usuario")
    user = models.ForeignKey(
        User, on_delete=models.DO_NOTHING, db_column="id_usuario_fk", related_name="+"
    )
    device = models.ForeignKey(
        Device, on_delete=models.DO_NOTHING, db_column="id_dispositivo_fk", related_name="pins"
    )
    pin_hash = models.CharField(db_column="hash_pin", max_length=200, editable=False)
    failed_attempts = models.IntegerField(db_column="intentos_fallidos", default=0)
    locked_until = models.DateTimeField(db_column="bloqueado_hasta", null=True, blank=True)

    class Meta(TenantModel.Meta):
        db_table = "sis_pin_usuario"
