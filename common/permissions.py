"""Permisos con un solo formato: `modulo.recurso.accion`.

Las claves van en español, como se guardan en la base. Ejemplo:
`catalogo.producto.inactivar`. No existe la acción "borrar".

Cada módulo declara sus permisos en su `permissions.py` y el comando
`sync_permissions` los carga a la base y a los roles iniciales de cada negocio.
"""

from dataclasses import dataclass
from importlib import import_module
from typing import Any

from django.conf import settings
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from common.auth import Principal

# Acciones básicas de todo recurso (claves de cat_accion).
VIEW = "ver"
CREATE = "crear"
EDIT = "editar"
DEACTIVATE = "inactivar"

# Roles con los que nace cada negocio. Se identifican por su nombre.
ROLE_OWNER = "Propietario"
ROLE_ADMIN = "Administrador"
ROLE_MANAGER = "Gerente"
ROLE_CASHIER = "Cajero"
ROLE_WAREHOUSE = "Almacenista"
ROLE_VIEWER = "Consulta"

SYSTEM_ROLES: dict[str, str] = {
    ROLE_OWNER: "Dueño del negocio. Tiene todos los permisos.",
    ROLE_ADMIN: "Administra el negocio completo, salvo el plan y la baja del negocio.",
    ROLE_MANAGER: "Opera catálogo, inventario, compras, ventas, caja y clientes.",
    ROLE_CASHIER: "Vende, atiende clientes y maneja su turno de caja.",
    ROLE_WAREHOUSE: "Maneja el inventario y recibe compras.",
    ROLE_VIEWER: "Solo consulta.",
}

# Qué acción de permiso exige cada acción de un viewset.
VIEWSET_ACTIONS: dict[str, str] = {
    "list": VIEW,
    "retrieve": VIEW,
    "create": CREATE,
    "update": EDIT,
    "partial_update": EDIT,
    "destroy": DEACTIVATE,
    "reactivate": DEACTIVATE,
    # Importar crea registros; cambiar los que ya existen exige además editar.
    "import_file": CREATE,
}


@dataclass(frozen=True)
class Permission:
    """Un permiso declarado por un módulo.

    `roles` son los roles iniciales que lo reciben. El propietario los recibe
    todos y no hace falta listarlo.
    """

    module: str
    resource: str
    action: str
    description: str
    roles: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"{self.module}.{self.resource}.{self.action}"

    def granted_to(self, role: str) -> bool:
        return role == ROLE_OWNER or role in self.roles


def crud(
    module: str,
    resource: str,
    label: str,
    *,
    view: tuple[str, ...] = (),
    manage: tuple[str, ...] = (),
) -> tuple[Permission, ...]:
    """Las cuatro acciones básicas de un recurso.

    `manage` son los roles que pueden ver, crear, editar e inactivar; `view`,
    los que además solo pueden ver.
    """
    viewers = tuple(dict.fromkeys((*manage, *view)))
    return (
        Permission(module, resource, VIEW, f"Ver {label}", viewers),
        Permission(module, resource, CREATE, f"Crear {label}", manage),
        Permission(module, resource, EDIT, f"Editar {label}", manage),
        Permission(module, resource, DEACTIVATE, f"Inactivar y reactivar {label}", manage),
    )


def declared_permissions() -> list[Permission]:
    """Todos los permisos que declaran los módulos, sin repetidos."""
    permissions: dict[str, Permission] = {}
    for module in settings.MODULES:
        declared: tuple[Permission, ...] = import_module(
            f"modules.{module}.permissions"
        ).PERMISSIONS
        for permission in declared:
            if permission.key in permissions:
                raise ValueError(f"El permiso '{permission.key}' está declarado dos veces.")
            permissions[permission.key] = permission
    return list(permissions.values())


class IsAuthenticatedPrincipal(BasePermission):
    """Basta con haber iniciado sesión. Para lo que es de la propia persona."""

    def has_permission(self, request: Request, view: Any) -> bool:
        return isinstance(request.user, Principal)


class HasModulePermission(BasePermission):
    """Exige el permiso `modulo.recurso.accion` que corresponde a la acción.

    La vista declara `permission_module` y `permission_resource`. Las acciones
    propias (por ejemplo `cancel`) declaran su acción de permiso en
    `permission_actions`; si es de otro recurso del módulo, como `recurso.accion`.
    Una vista que no declara nada queda cerrada.
    """

    def has_permission(self, request: Request, view: Any) -> bool:
        principal = request.user
        if not isinstance(principal, Principal):
            return False
        module = getattr(view, "permission_module", None)
        resource = getattr(view, "permission_resource", None)
        if not module or not resource:
            return False
        actions = {**VIEWSET_ACTIONS, **getattr(view, "permission_actions", {})}
        action = actions.get(getattr(view, "action", None) or "")
        if action is None:
            return False
        permission = action if "." in action else f"{resource}.{action}"
        return principal.can(f"{module}.{permission}")
