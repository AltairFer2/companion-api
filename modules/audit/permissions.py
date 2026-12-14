"""Permisos que declara el módulo `audit`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import ROLE_ADMIN, VIEW, Permission

MODULE_KEY = "auditoria"

PERMISSIONS: tuple[Permission, ...] = (
    Permission(MODULE_KEY, "bitacora", VIEW, "Consultar la bitácora de cambios", (ROLE_ADMIN,)),
)
