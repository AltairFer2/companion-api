"""Permisos que declara el módulo `org`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import (
    DEACTIVATE,
    EDIT,
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_VIEWER,
    VIEW,
    Permission,
    crud,
)

MODULE_KEY = "organizacion"

_VIEWERS = (ROLE_ADMIN, ROLE_MANAGER, ROLE_VIEWER)

PERMISSIONS: tuple[Permission, ...] = (
    Permission(MODULE_KEY, "negocio", VIEW, "Ver los datos del negocio", _VIEWERS),
    Permission(MODULE_KEY, "negocio", EDIT, "Editar los datos del negocio", (ROLE_ADMIN,)),
    # Solo el propietario puede dar de baja el negocio.
    Permission(MODULE_KEY, "negocio", DEACTIVATE, "Inactivar el negocio"),
    *crud(
        MODULE_KEY, "sucursal", "sucursales", manage=(ROLE_ADMIN,), view=(ROLE_MANAGER, ROLE_VIEWER)
    ),
    Permission(MODULE_KEY, "propiedad", VIEW, "Ver las propiedades del negocio", _VIEWERS),
    Permission(MODULE_KEY, "propiedad", EDIT, "Cambiar las propiedades del negocio", (ROLE_ADMIN,)),
)
