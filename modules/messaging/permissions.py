"""Permisos que declara el módulo `messaging`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import Permission

MODULE_KEY = "mensajeria"

PERMISSIONS: tuple[Permission, ...] = ()
