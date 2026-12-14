"""Permisos que declara el módulo `inventory`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import Permission

MODULE_KEY = "inventario"

PERMISSIONS: tuple[Permission, ...] = ()
