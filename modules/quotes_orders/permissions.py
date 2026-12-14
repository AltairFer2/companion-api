"""Permisos que declara el módulo `quotes_orders`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import Permission

MODULE_KEY = "cotizaciones_pedidos"

PERMISSIONS: tuple[Permission, ...] = ()
