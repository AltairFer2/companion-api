"""Permisos que declara el módulo `iam`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import ROLE_ADMIN, ROLE_MANAGER, ROLE_VIEWER, Permission, crud

MODULE_KEY = "acceso"

_VIEWERS = (ROLE_MANAGER, ROLE_VIEWER)

PERMISSIONS: tuple[Permission, ...] = (
    # Incluye invitaciones y PIN de cajeros: son la forma de dar de alta a un usuario.
    *crud(MODULE_KEY, "usuario", "usuarios", manage=(ROLE_ADMIN,), view=_VIEWERS),
    *crud(MODULE_KEY, "rol", "roles y sus permisos", manage=(ROLE_ADMIN,), view=_VIEWERS),
    *crud(MODULE_KEY, "dispositivo", "dispositivos", manage=(ROLE_ADMIN,), view=_VIEWERS),
)
