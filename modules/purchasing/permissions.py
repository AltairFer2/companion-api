"""Permisos que declara el módulo `purchasing`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import Permission

MODULE_KEY = "compras"

PERMISSIONS: tuple[Permission, ...] = ()
