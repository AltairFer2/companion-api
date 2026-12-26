"""API pública del módulo `iam`.

Inicio de sesión con la identidad de Firebase, sesiones con tokens propios,
roles y permisos, invitaciones, dispositivos y PIN de cajeros.
"""

import json
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

from common import catalogs, tenancy
from common.auth import Principal
from common.constants import (
    ACTION_IDS,
    ACTION_KEYS,
    AUDIT_OPERATION_ACCESS_DENIED,
    AUDIT_OPERATION_LOGIN,
    AUTH_METHOD_GOOGLE,
    AUTH_METHOD_PIN,
    IDENTITY_PROVIDER_GOOGLE,
    MODULE_IDS,
    MODULE_KEYS,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
)
from common.errors import DomainError, NotFoundError
from common.permissions import ROLE_OWNER, SYSTEM_ROLES, Permission, declared_permissions
from common.services import BaseService
from modules.catalog import services as catalog
from modules.iam import tokens
from modules.iam.firebase import FirebaseIdentity
from modules.iam.models import (
    Device,
    DeviceCredential,
    Identity,
    Invitation,
    Membership,
    MembershipBranch,
    PermissionRecord,
    Role,
    RolePermission,
    Session,
    User,
    UserPin,
)
from modules.org import services as org

INVITATION_DAYS = 7
PIN_MIN_DIGITS = 4
PIN_MAX_DIGITS = 8
PIN_MAX_ATTEMPTS = 5
PIN_LOCK_MINUTES = 15

_pin_hasher = PasswordHasher()


# --- Errores --------------------------------------------------------------------


class EmailNotVerifiedError(DomainError):
    status_code = 403
    default_code = "correo_no_verificado"
    default_detail = "Tu correo no está verificado. Verifícalo en tu cuenta de Google."


class RegistrationRequiredError(DomainError):
    status_code = 409
    default_code = "registro_requerido"
    default_detail = "No perteneces a ningún negocio. Registra el tuyo para continuar."


class TenantSelectionRequiredError(DomainError):
    status_code = 409
    default_code = "seleccion_de_negocio_requerida"
    default_detail = "Perteneces a más de un negocio. Elige a cuál quieres entrar."


class SystemRoleError(DomainError):
    default_code = "rol_de_sistema"
    default_detail = "Los roles iniciales no se pueden modificar. Crea un rol propio."


class RoleInUseError(DomainError):
    default_code = "rol_en_uso"
    default_detail = "Hay usuarios con ese rol. Cámbiales el rol antes de inactivarlo."


class OwnerProtectedError(DomainError):
    default_code = "propietario_protegido"
    default_detail = "Solo el propietario puede cambiar o revocar a un propietario."


class InvalidPinError(DomainError):
    default_code = "pin_invalido"
    default_detail = f"El PIN debe tener de {PIN_MIN_DIGITS} a {PIN_MAX_DIGITS} dígitos."


class UnknownThemeError(DomainError):
    default_code = "tema_desconocido"
    default_detail = "Ese tema no existe."


class AlreadyMemberError(DomainError):
    status_code = 409
    default_code = "ya_es_miembro"
    default_detail = "Esa persona ya pertenece al negocio."


# --- Resultados -----------------------------------------------------------------


@dataclass(frozen=True)
class SessionGrant:
    access_token: str
    expires_in: int
    refresh_token: str
    summary: dict[str, Any]


@dataclass(frozen=True)
class BusinessRegistration:
    name: str
    business_type_id: int
    time_zone_id: int


# --- Permisos y roles -----------------------------------------------------------


def _permission_key(record: PermissionRecord) -> str:
    return f"{MODULE_KEYS[record.module_id]}.{record.resource}.{ACTION_KEYS[record.action_id]}"


@transaction.atomic
def sync_permission_catalog() -> dict[str, PermissionRecord]:
    """Deja `sis_permiso` igual a lo que declaran los módulos. Devuelve clave -> registro."""
    declared = {permission.key: permission for permission in declared_permissions()}
    existing = {_permission_key(record): record for record in PermissionRecord.all_objects.all()}
    for key, permission in declared.items():
        record = existing.get(key)
        if record is None:
            existing[key] = PermissionRecord.all_objects.create(
                module_id=MODULE_IDS[permission.module],
                resource=permission.resource,
                action_id=ACTION_IDS[permission.action],
                description=permission.description,
            )
        elif not record.is_active or record.description != permission.description:
            record.description = permission.description
            record.status_id = STATUS_ACTIVE
            record.save(update_fields=["description", "status_id"])
    for key, record in existing.items():
        if key not in declared and record.is_active:
            record.set_active(False)
    return {key: record for key, record in existing.items() if key in declared}


def _set_role_permissions(role: Role, wanted: Iterable[PermissionRecord]) -> None:
    """Deja al rol exactamente con los permisos indicados. Quitar inactiva."""
    wanted_ids = {record.id for record in wanted}
    grants = {grant.permission_id: grant for grant in RolePermission.all_objects.filter(role=role)}
    for permission_id in wanted_ids - grants.keys():
        RolePermission.objects.create(role=role, permission_id=permission_id)
    for permission_id, grant in grants.items():
        should_be_active = permission_id in wanted_ids
        if grant.is_active != should_be_active:
            grant.set_active(should_be_active)


@transaction.atomic
def sync_system_roles(catalog: Mapping[str, PermissionRecord] | None = None) -> dict[str, Role]:
    """Crea o actualiza los seis roles iniciales del negocio de la transacción."""
    records = catalog if catalog is not None else sync_permission_catalog()
    declared: list[Permission] = declared_permissions()
    roles: dict[str, Role] = {}
    for name, description in SYSTEM_ROLES.items():
        role, _ = Role.all_objects.get_or_create(
            name=name, defaults={"description": description, "is_system": True}
        )
        _set_role_permissions(
            role,
            (records[permission.key] for permission in declared if permission.granted_to(name)),
        )
        roles[name] = role
    return roles


def role_permission_keys(role_id: uuid.UUID) -> frozenset[str]:
    records = PermissionRecord.objects.filter(
        grants__role_id=role_id, grants__status_id=STATUS_ACTIVE
    )
    return frozenset(_permission_key(record) for record in records)


class RoleService(BaseService[Role]):
    """Roles propios del negocio. Los seis iniciales no se modifican."""

    model = Role

    def _records(self, keys: Iterable[str]) -> list[PermissionRecord]:
        catalog = sync_permission_catalog()
        unknown = sorted(set(keys) - catalog.keys())
        if unknown:
            raise DomainError(f"Permisos desconocidos: {', '.join(unknown)}")
        return [catalog[key] for key in keys]

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Role:
        fields = dict(data)
        keys = fields.pop("permission_keys", [])
        role = super().create({**fields, "is_system": False})
        _set_role_permissions(role, self._records(keys))
        return role

    @transaction.atomic
    def update(
        self, instance: Role, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Role:
        if instance.is_system:
            raise SystemRoleError()
        fields = dict(changes)
        keys = fields.pop("permission_keys", None)
        role = super().update(instance, fields, expected_version=expected_version)
        if keys is not None:
            _set_role_permissions(role, self._records(keys))
        return role

    @transaction.atomic
    def deactivate(self, instance: Role) -> Role:
        if instance.is_system:
            raise SystemRoleError()
        if Membership.objects.filter(role=instance, tenant_id=instance.tenant_id).exists():
            raise RoleInUseError()
        return super().deactivate(instance)


# --- Identidad y pertenencia ----------------------------------------------------


def _find_or_create_user(identity: FirebaseIdentity) -> User:
    """La persona que corresponde a una identidad de Firebase.

    Una cuenta solo se vincula por correo si Firebase lo marca como verificado.
    """
    if not identity.email_verified:
        raise EmailNotVerifiedError()
    known: Identity | None = (
        Identity.objects.select_related("user").filter(firebase_uid=identity.uid).first()
    )
    if known is not None:
        if not known.user.is_active:
            raise AuthenticationFailed("Tu acceso fue revocado.")
        known.last_login_at = timezone.now()
        known.save(update_fields=["last_login_at"])
        return known.user

    user: User | None = User.all_objects.filter(
        email_fingerprint=User.email.fingerprint_of(identity.email)
    ).first()
    if user is None:
        user = User(name=identity.name)
        user.email = identity.email
        user.save(force_insert=True)
    elif not user.is_active:
        raise AuthenticationFailed("Tu acceso fue revocado.")
    record = Identity(
        user=user,
        provider_id=IDENTITY_PROVIDER_GOOGLE,
        firebase_uid=identity.uid,
        email_verified=True,
        last_login_at=timezone.now(),
    )
    record.email = identity.email
    record.save(force_insert=True)
    return user


def _membership(user_id: uuid.UUID, tenant_id: uuid.UUID) -> Membership | None:
    """La pertenencia activa de una persona a un negocio.

    La base deja ver a cada quien sus pertenencias en todos sus negocios, así
    que el negocio se filtra siempre de forma explícita.
    """
    membership: Membership | None = Membership.objects.filter(
        user_id=user_id, tenant_id=tenant_id
    ).first()
    return membership


def _grant_membership(
    user: User, role: Role, *, is_owner: bool = False, branch_id: uuid.UUID | None = None
) -> Membership:
    """Da o devuelve el acceso de una persona al negocio de la transacción."""
    tenant_id = tenancy.current_tenant_id()
    membership: Membership | None = Membership.all_objects.filter(
        user=user, tenant_id=tenant_id
    ).first()
    if membership is None:
        membership = Membership.objects.create(
            user=user,
            role=role,
            is_owner=is_owner,
            all_branches=branch_id is None,
            joined_at=timezone.now(),
        )
    else:
        membership.role = role
        membership.all_branches = branch_id is None
        membership.status_id = STATUS_ACTIVE
        membership.save(update_fields=["role", "all_branches", "status_id"])
    _set_membership_branches(membership, [] if branch_id is None else [branch_id])
    return membership


def _set_membership_branches(membership: Membership, branch_ids: Iterable[uuid.UUID]) -> None:
    wanted = set(branch_ids)
    links = {
        link.branch_id: link for link in MembershipBranch.all_objects.filter(membership=membership)
    }
    for branch_id in wanted - links.keys():
        org.ensure_branch(branch_id)
        MembershipBranch.objects.create(membership=membership, branch_id=branch_id)
    for branch_id, link in links.items():
        should_be_active = branch_id in wanted
        if link.is_active != should_be_active:
            link.set_active(should_be_active)


def _accept_pending_invitations(user: User, email: str) -> None:
    """Acepta las invitaciones vigentes que esperan a este correo verificado."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_invitacion, id_negocio FROM sis.invitaciones_por_correo(%s)",
            [Invitation.email.fingerprint_of(email)],
        )
        pending = cursor.fetchall()
    for invitation_id, tenant_id in pending:
        with tenancy.as_tenant(tenant_id):
            invitation = Invitation.objects.select_for_update().get(pk=invitation_id)
            _grant_membership(user, invitation.role, branch_id=invitation.branch_id)
            invitation.accepted_at = timezone.now()
            invitation.accepted_by = user
            invitation.save(update_fields=["accepted_at", "accepted_by"])


def _register_business(user: User, registration: BusinessRegistration) -> Membership:
    """Registrar un negocio lo crea con su catálogo, sus formas de pago y su plantilla
    de ticket iniciales.

    Quien lo registra queda como propietario. Una persona puede registrar varios
    negocios: cada uno es independiente y entra a ellos eligiendo con cuál trabajar.
    """
    # `sales` usa `iam` para los dispositivos: importarlo arriba cerraría el ciclo.
    # Lo mismo `messaging`, que lee las ventas.
    from modules.messaging import services as messaging
    from modules.sales import services as sales

    org.create_business(
        name=registration.name,
        business_type_id=registration.business_type_id,
        time_zone_id=registration.time_zone_id,
    )
    catalog.prepare_new_business(registration.business_type_id)
    sales.ensure_default_payment_methods()
    messaging.default_template()
    roles = sync_system_roles()
    return _grant_membership(user, roles[ROLE_OWNER], is_owner=True)


def _available_memberships(user_id: uuid.UUID) -> tuple[list[Membership], dict[uuid.UUID, str]]:
    """Las pertenencias de la persona a negocios activos, con el nombre de cada negocio.

    La base le deja ver sus pertenencias en todos sus negocios, aunque la
    transacción esté en uno solo.
    """
    memberships: list[Membership] = list(Membership.objects.filter(user_id=user_id))
    names = org.business_names([membership.tenant_id for membership in memberships])
    return [item for item in memberships if item.tenant_id in names], names


def _choose_membership(
    user: User, tenant_id: uuid.UUID | None, registration: BusinessRegistration | None
) -> Membership:
    if registration is not None:
        return _register_business(user, registration)
    available, names = _available_memberships(user.id)
    if not available:
        raise RegistrationRequiredError()
    if tenant_id is not None:
        chosen = next((item for item in available if item.tenant_id == tenant_id), None)
        if chosen is None:
            raise AuthenticationFailed("No tienes acceso a ese negocio.")
        return chosen
    if len(available) == 1:
        return available[0]
    raise TenantSelectionRequiredError(
        data={
            "businesses": [
                {"id": str(item.tenant_id), "name": names[item.tenant_id]} for item in available
            ]
        }
    )


# --- Dispositivos ---------------------------------------------------------------


def _verify_device(device_id: uuid.UUID, credential: str) -> Device:
    """El dispositivo activo del negocio de la transacción con esa credencial."""
    device: Device | None = Device.objects.filter(
        pk=device_id, credential__credential_hash=tokens.hash_secret(credential)
    ).first()
    if device is None:
        raise AuthenticationFailed("El dispositivo no está enrolado o fue revocado.")
    return device


# La credencial de dispositivo que el navegador guarda de cada negocio, por el id del negocio.
BrowserDevices = Mapping[str, str]


def _browser_device(tenant_id: uuid.UUID, browser_devices: BrowserDevices | None) -> Device | None:
    """El dispositivo activo del negocio de la transacción que el navegador dice ser.

    El navegador presenta su credencial solo, sin que nadie la escriba: si ya no
    sirve (el dispositivo se revocó o no es de este negocio) no es un intento
    fallido de entrar, y la sesión queda sin dispositivo.
    """
    credential = (browser_devices or {}).get(str(tenant_id))
    if not credential:
        return None
    device: Device | None = Device.objects.filter(
        credential__credential_hash=tokens.hash_secret(credential)
    ).first()
    return device


class DeviceService(BaseService[Device]):
    model = Device

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Device:
        """Enrola un dispositivo. Su credencial se entrega una sola vez."""
        org.ensure_branch(data["branch_id"])
        credential = tokens.new_secret()
        device = super().create(
            {**data, "enrolled_by_id": tenancy.current().user_id, "enrolled_at": timezone.now()}
        )
        DeviceCredential.objects.create(
            device=device, credential_hash=tokens.hash_secret(credential)
        )
        device.plain_credential = credential
        return device

    @transaction.atomic
    def update(
        self, instance: Device, changes: Mapping[str, Any], *, expected_version: int | None = None
    ) -> Device:
        if "branch_id" in changes:
            org.ensure_branch(changes["branch_id"])
        return super().update(instance, changes, expected_version=expected_version)


def device_series(device_id: uuid.UUID) -> str:
    """Serie del dispositivo, con la que se arman los folios de venta."""
    series: str | None = (
        Device.objects.filter(pk=device_id).values_list("series", flat=True).first()
    )
    if series is None:
        raise NotFoundError("El dispositivo no existe o fue revocado.")
    return series


def device_branch(device_id: uuid.UUID) -> uuid.UUID:
    branch_id: uuid.UUID | None = (
        Device.objects.filter(pk=device_id).values_list("branch_id", flat=True).first()
    )
    if branch_id is None:
        raise NotFoundError("El dispositivo no existe o fue revocado.")
    return branch_id


def user_can_access_branch(user_id: uuid.UUID, branch_id: uuid.UUID) -> bool:
    """Si la persona puede operar en esa sucursal del negocio de la transacción."""
    membership = _membership(user_id, tenancy.current_tenant_id())
    if membership is None:
        return False
    if membership.all_branches:
        return True
    return MembershipBranch.objects.filter(membership=membership, branch_id=branch_id).exists()


# --- Sesiones -------------------------------------------------------------------


def _record_access(operation: int, record_id: uuid.UUID, detail: dict[str, Any]) -> None:
    """Deja en la bitácora un inicio de sesión o un acceso rechazado."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT aud.registrar_acceso(%s::smallint, %s, %s::jsonb)",
            [operation, record_id, json.dumps(detail)],
        )


def _build_principal(membership: Membership, session: Session) -> Principal:
    branch_ids: frozenset[uuid.UUID] = frozenset()
    if not membership.all_branches:
        branch_ids = frozenset(
            MembershipBranch.objects.filter(membership=membership).values_list(
                "branch_id", flat=True
            )
        )
    return Principal(
        user_id=membership.user_id,
        tenant_id=membership.tenant_id,
        session_id=session.id,
        role_id=membership.role_id,
        permissions=role_permission_keys(membership.role_id),
        is_owner=membership.is_owner,
        device_id=session.device_id,
        all_branches=membership.all_branches,
        branch_ids=branch_ids,
    )


def load_principal(claims: tokens.AccessClaims) -> Principal:
    """Quién hace la petición, comprobado contra la base en cada llamada.

    Así revocar a una persona, cerrar su sesión o revocar su dispositivo surte
    efecto en su siguiente petición.
    """
    session: Session | None = Session.objects.filter(
        pk=claims.session_id, user_id=claims.user_id, expires_at__gt=timezone.now()
    ).first()
    if session is None or session.device_id != claims.device_id:
        raise AuthenticationFailed("La sesión se cerró o ya venció.")
    membership = _membership(claims.user_id, claims.tenant_id)
    if membership is None or not User.objects.filter(pk=claims.user_id).exists():
        raise AuthenticationFailed("Tu acceso a este negocio fue revocado.")
    if not org.business_names([claims.tenant_id]):
        raise AuthenticationFailed("El negocio está suspendido.")
    if session.device_id is not None and not Device.objects.filter(pk=session.device_id).exists():
        raise AuthenticationFailed("El dispositivo fue revocado.")
    return _build_principal(membership, session)


def summarize(principal: Principal) -> dict[str, Any]:
    """Lo que la app necesita saber de la sesión. Es el resumen de permisos que
    guarda cifrado para trabajar sin conexión."""
    user = User.objects.get(pk=principal.user_id)
    role = Role.all_objects.get(pk=principal.role_id)
    business = org.get_business(principal.tenant_id)
    device: Device | None = (
        Device.objects.filter(pk=principal.device_id).first() if principal.device_id else None
    )
    branch_ids = org.branch_ids() if principal.all_branches else sorted(principal.branch_ids)
    names = org.branch_names(list(branch_ids))
    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "photo_url": user.photo_url,
            "cover_url": user.cover_url,
            "icon": user.icon,
            "theme_id": user.theme_id,
        },
        "business": {
            "id": business.id,
            "name": business.name,
            "business_type_id": business.business_type_id,
            "time_zone_id": business.time_zone_id,
            "logo_url": business.logo_url,
        },
        "role": {"id": role.id, "name": role.name},
        "is_owner": principal.is_owner,
        "permissions": sorted(principal.permissions),
        "all_branches": principal.all_branches,
        "branches": [
            {"id": branch_id, "name": names.get(branch_id, "")} for branch_id in branch_ids
        ],
        "device": None
        if device is None
        else {
            "id": device.id,
            "name": device.name,
            "series": device.series,
            "branch_id": device.branch_id,
        },
        "session_id": principal.session_id,
        "businesses": _business_choices(principal.user_id),
    }


def _business_choices(user_id: uuid.UUID) -> list[dict[str, Any]]:
    available, names = _available_memberships(user_id)
    choices = [{"id": item.tenant_id, "name": names[item.tenant_id]} for item in available]
    return sorted(choices, key=lambda choice: str(choice["name"]).casefold())


def _grant(membership: Membership, session: Session, refresh_token: str) -> SessionGrant:
    access_token, expires_in = tokens.issue_access_token(
        tokens.AccessClaims(
            user_id=membership.user_id,
            tenant_id=membership.tenant_id,
            session_id=session.id,
            device_id=session.device_id,
        )
    )
    return SessionGrant(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=refresh_token,
        summary=summarize(_build_principal(membership, session)),
    )


def _open_session(
    membership: Membership, device: Device | None, auth_method_id: int
) -> SessionGrant:
    refresh_token = tokens.new_secret()
    now = timezone.now()
    session: Session = Session.objects.create(
        user_id=membership.user_id,
        device=device,
        auth_method_id=auth_method_id,
        refresh_token_hash=tokens.hash_secret(refresh_token),
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_DAYS),
        last_used_at=now,
    )
    if device is not None:
        device.last_seen_at = now
        device.save(update_fields=["last_seen_at"])
    _record_access(
        AUDIT_OPERATION_LOGIN, session.id, {"id_metodo_autenticacion_fk": auth_method_id}
    )
    return _grant(membership, session, refresh_token)


def _enter_tenant(
    user_id: uuid.UUID, tenant_id: uuid.UUID, device_id: uuid.UUID | None = None
) -> None:
    tenancy.activate(
        replace(tenancy.current(), user_id=user_id, tenant_id=tenant_id, device_id=device_id)
    )


@transaction.atomic
def exchange(
    identity: FirebaseIdentity,
    *,
    tenant_id: uuid.UUID | None = None,
    registration: BusinessRegistration | None = None,
    device_id: uuid.UUID | None = None,
    device_credential: str = "",
    browser_devices: BrowserDevices | None = None,
) -> SessionGrant:
    """Cambia una identidad verificada de Firebase por una sesión de Mitsu.

    El dispositivo que se indica con su credencial tiene que ser válido. Sin él,
    la sesión se liga al dispositivo que el navegador tenga enrolado en el negocio.
    """
    user = _find_or_create_user(identity)
    tenancy.activate(replace(tenancy.current(), user_id=user.id))
    _accept_pending_invitations(user, identity.email)
    membership = _choose_membership(user, tenant_id, registration)
    _enter_tenant(user.id, membership.tenant_id)
    device = (
        _verify_device(device_id, device_credential)
        if device_id
        else _browser_device(membership.tenant_id, browser_devices)
    )
    if device is not None:
        _enter_tenant(user.id, membership.tenant_id, device.id)
    return _open_session(membership, device, AUTH_METHOD_GOOGLE)


@transaction.atomic
def switch_business(
    principal: Principal,
    *,
    tenant_id: uuid.UUID | None = None,
    registration: BusinessRegistration | None = None,
    browser_devices: BrowserDevices | None = None,
) -> SessionGrant:
    """Pasa la sesión a otro negocio de la persona, o al que registra en ese momento.

    Cada sesión pertenece a un solo negocio: la actual se cierra y se abre otra,
    sin volver a pedir la cuenta de Google. El dispositivo enrolado pertenece al
    negocio anterior, así que no pasa al nuevo: la sesión se liga al que el
    navegador tenga enrolado en el negocio al que entra, si tiene uno.
    """
    session: Session = Session.objects.get(pk=principal.session_id)
    session.set_active(False)
    user: User = User.objects.get(pk=principal.user_id)
    tenancy.activate(replace(tenancy.current(), user_id=user.id, tenant_id=None, device_id=None))
    try:
        membership = _choose_membership(user, tenant_id, registration)
    except AuthenticationFailed as failure:
        # La persona sí está identificada: lo que le falta es acceso a ese negocio.
        raise PermissionDenied(failure.detail) from failure
    _enter_tenant(user.id, membership.tenant_id)
    device = _browser_device(membership.tenant_id, browser_devices)
    if device is not None:
        _enter_tenant(user.id, membership.tenant_id, device.id)
    return _open_session(membership, device, session.auth_method_id)


@transaction.atomic
def refresh(refresh_token: str, browser_devices: BrowserDevices | None = None) -> SessionGrant:
    """Renueva la sesión. El token de renovación anterior deja de servir.

    Una sesión sin dispositivo se liga al que el navegador tenga enrolado en su
    negocio: pudo enrolarse después de abrirla.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_sesion, id_negocio, id_usuario FROM sis.sesion_por_token(%s)",
            [tokens.hash_secret(refresh_token)],
        )
        row = cursor.fetchone()
    if row is None:
        raise AuthenticationFailed("La sesión se cerró o ya venció.")
    session_id, tenant_id, user_id = row
    _enter_tenant(user_id, tenant_id)
    session = Session.objects.select_for_update().get(pk=session_id)
    device = None if session.device_id else _browser_device(tenant_id, browser_devices)
    if device is not None:
        session.device = device
        session.save(update_fields=["device"])
    principal = load_principal(
        tokens.AccessClaims(user_id, tenant_id, session.id, session.device_id)
    )
    membership = _membership(principal.user_id, principal.tenant_id)
    if membership is None:  # pragma: no cover - load_principal ya lo comprobó
        raise AuthenticationFailed("Tu acceso a este negocio fue revocado.")
    new_refresh_token = tokens.new_secret()
    now = timezone.now()
    session.refresh_token_hash = tokens.hash_secret(new_refresh_token)
    session.last_used_at = now
    session.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_DAYS)
    session.save(update_fields=["refresh_token_hash", "last_used_at", "expires_at"])
    return _grant(membership, session, new_refresh_token)


@transaction.atomic
def logout(principal: Principal) -> None:
    session: Session | None = Session.objects.filter(pk=principal.session_id).first()
    if session is not None:
        session.set_active(False)


@transaction.atomic
def logout_with_refresh_token(refresh_token: str) -> None:
    """Cierra la sesión dueña de ese token de renovación. Si no existe, no hace nada.

    Lo usa la app del navegador, que puede pedir el cierre aunque su token de
    acceso ya haya vencido.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id_sesion, id_negocio, id_usuario FROM sis.sesion_por_token(%s)",
            [tokens.hash_secret(refresh_token)],
        )
        row = cursor.fetchone()
    if row is None:
        return
    session_id, tenant_id, user_id = row
    _enter_tenant(user_id, tenant_id)
    session: Session | None = Session.objects.filter(pk=session_id).first()
    if session is not None:
        session.set_active(False)


PROFILE_IMAGE_FIELDS = ("photo_url", "cover_url")


@transaction.atomic
def update_profile(principal: Principal, changes: Mapping[str, Any]) -> dict[str, Any]:
    """Cambia el perfil de quien tiene la sesión: nombre, foto o icono, portada y tema."""
    user = User.objects.select_for_update().get(pk=principal.user_id)
    for name in PROFILE_IMAGE_FIELDS:
        if name in changes:
            org.ensure_image_url(changes[name], current=getattr(user, name))
    if "theme_id" in changes and changes["theme_id"] not in catalogs.by_id(catalogs.THEMES):
        raise UnknownThemeError()
    for name, value in changes.items():
        setattr(user, name, value)
    user.save(update_fields=list(changes))
    return summarize(principal)


@transaction.atomic
def attach_device(principal: Principal, device_id: uuid.UUID, credential: str) -> SessionGrant:
    """Liga la sesión actual a un dispositivo enrolado, para poder vender en él."""
    device = _verify_device(device_id, credential)
    session = Session.objects.select_for_update().get(pk=principal.session_id)
    session.device = device
    refresh_token = tokens.new_secret()
    session.refresh_token_hash = tokens.hash_secret(refresh_token)
    session.save(update_fields=["device", "refresh_token_hash"])
    device.last_seen_at = timezone.now()
    device.save(update_fields=["last_seen_at"])
    membership = _membership(principal.user_id, principal.tenant_id)
    if membership is None:  # pragma: no cover - la petición ya venía autenticada
        raise AuthenticationFailed("Tu acceso a este negocio fue revocado.")
    return _grant(membership, session, refresh_token)


# --- PIN de cajeros -------------------------------------------------------------


def _validate_pin(pin: str) -> None:
    if not (pin.isdigit() and PIN_MIN_DIGITS <= len(pin) <= PIN_MAX_DIGITS):
        raise InvalidPinError()


@transaction.atomic
def set_pin(user_id: uuid.UUID, device_id: uuid.UUID, pin: str) -> UserPin:
    """Da de alta o cambia el PIN de una persona en un dispositivo."""
    _validate_pin(pin)
    tenant_id = tenancy.current_tenant_id()
    if _membership(user_id, tenant_id) is None:
        raise NotFoundError("Esa persona no pertenece al negocio.")
    device = Device.objects.filter(pk=device_id).first()
    if device is None:
        raise NotFoundError("El dispositivo no existe o fue revocado.")
    user_pin: UserPin | None = UserPin.all_objects.filter(user_id=user_id, device=device).first()
    if user_pin is None:
        user_pin = UserPin(user_id=user_id, device=device)
    user_pin.pin_hash = _pin_hasher.hash(pin)
    user_pin.failed_attempts = 0
    user_pin.locked_until = None
    user_pin.status_id = STATUS_ACTIVE
    user_pin.save()
    return user_pin


def _pin_matches(user_pin: UserPin, pin: str) -> bool:
    try:
        return bool(_pin_hasher.verify(user_pin.pin_hash, pin))
    except Argon2Error, InvalidHashError:
        return False


@transaction.atomic
def pin_login(
    device_id: uuid.UUID, device_credential: str, user_id: uuid.UUID, pin: str
) -> SessionGrant | None:
    """Entrada de un cajero con su PIN, en un dispositivo ya enrolado.

    Devuelve `None` si el PIN no coincide o está bloqueado. No lanza un error
    para que el intento fallido quede guardado al confirmar la transacción.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT sis.negocio_de_dispositivo(%s)", [device_id])
        row = cursor.fetchone()
    tenant_id: uuid.UUID | None = row[0] if row else None
    if tenant_id is None:
        raise AuthenticationFailed("El dispositivo no está enrolado o fue revocado.")
    _enter_tenant(user_id, tenant_id)
    device = _verify_device(device_id, device_credential)
    membership = _membership(user_id, tenant_id)
    user_pin: UserPin | None = (
        UserPin.objects.select_for_update().filter(user_id=user_id, device=device).first()
    )
    if membership is None or user_pin is None:
        raise AuthenticationFailed("PIN incorrecto.")

    now = timezone.now()
    if user_pin.locked_until is not None and user_pin.locked_until > now:
        _record_access(AUDIT_OPERATION_ACCESS_DENIED, user_pin.id, {"motivo": "pin_bloqueado"})
        return None
    if not _pin_matches(user_pin, pin):
        user_pin.failed_attempts += 1
        if user_pin.failed_attempts >= PIN_MAX_ATTEMPTS:
            user_pin.locked_until = now + timedelta(minutes=PIN_LOCK_MINUTES)
            user_pin.failed_attempts = 0
        user_pin.save(update_fields=["failed_attempts", "locked_until"])
        _record_access(AUDIT_OPERATION_ACCESS_DENIED, user_pin.id, {"motivo": "pin_incorrecto"})
        return None

    user_pin.failed_attempts = 0
    user_pin.locked_until = None
    user_pin.save(update_fields=["failed_attempts", "locked_until"])
    _enter_tenant(user_id, tenant_id, device.id)
    return _open_session(membership, device, AUTH_METHOD_PIN)


# --- Administración de usuarios ---------------------------------------------------


class MemberService(BaseService[Membership]):
    """Las personas de un negocio. Inactivar a una es revocarle el acceso."""

    model = Membership

    def _guard_owner(self, instance: Membership) -> None:
        actor = _membership(_current_user_id(), instance.tenant_id)
        if instance.is_owner and not (actor and actor.is_owner):
            raise OwnerProtectedError()

    @transaction.atomic
    def update(
        self,
        instance: Membership,
        changes: Mapping[str, Any],
        *,
        expected_version: int | None = None,
    ) -> Membership:
        self._guard_owner(instance)
        fields = dict(changes)
        branch_ids = fields.pop("branch_ids", None)
        membership = super().update(instance, fields, expected_version=expected_version)
        if branch_ids is not None:
            _set_membership_branches(membership, [] if membership.all_branches else branch_ids)
        return membership

    @transaction.atomic
    def deactivate(self, instance: Membership) -> Membership:
        self._guard_owner(instance)
        if instance.is_owner:
            raise OwnerProtectedError("El propietario no puede quedarse sin acceso a su negocio.")
        Session.objects.filter(user_id=instance.user_id).update(status_id=STATUS_INACTIVE)
        return super().deactivate(instance)


def _current_user_id() -> uuid.UUID:
    user_id = tenancy.current().user_id
    if user_id is None:
        raise AuthenticationFailed("No hay una sesión activa.")
    return user_id


class InvitationService(BaseService[Invitation]):
    """Se entra a un negocio solo por invitación, aceptada con un correo verificado."""

    model = Invitation

    @transaction.atomic
    def create(self, data: Mapping[str, Any]) -> Invitation:
        fields = dict(data)
        email = fields.pop("email")
        role: Role = fields["role"]
        if role.name == ROLE_OWNER and role.is_system:
            raise OwnerProtectedError("El rol de propietario no se asigna por invitación.")
        if fields.get("branch_id") is not None:
            org.ensure_branch(fields["branch_id"])
        existing: User | None = User.objects.filter(
            email_fingerprint=User.email.fingerprint_of(email)
        ).first()
        if (
            existing is not None
            and _membership(existing.id, tenancy.current_tenant_id()) is not None
        ):
            raise AlreadyMemberError()
        # Una invitación nueva al mismo correo sustituye a las anteriores.
        for previous in Invitation.objects.filter(
            email_fingerprint=Invitation.email.fingerprint_of(email), accepted_at__isnull=True
        ):
            previous.set_active(False)
        token = tokens.new_secret()
        invitation = Invitation(
            **fields,
            token_hash=tokens.hash_secret(token),
            expires_at=timezone.now() + timedelta(days=INVITATION_DAYS),
        )
        invitation.email = email
        invitation.save(force_insert=True)
        return invitation


def user_names(user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Nombre de cada persona, para mostrar quién hizo algo."""
    return dict(User.all_objects.filter(pk__in=set(user_ids)).values_list("id", "name"))
