"""Permisos que declara el módulo `catalog`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import (
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    ROLE_WAREHOUSE,
    Permission,
    crud,
)

MODULE_KEY = "catalogo"

_MANAGERS = (ROLE_ADMIN, ROLE_MANAGER)
# Quien vende o maneja el almacén necesita consultar el catálogo.
_VIEWERS = (ROLE_CASHIER, ROLE_WAREHOUSE, ROLE_VIEWER)

PERMISSIONS: tuple[Permission, ...] = (
    *crud(MODULE_KEY, "categoria", "categorías", manage=_MANAGERS, view=_VIEWERS),
    *crud(MODULE_KEY, "marca", "marcas", manage=_MANAGERS, view=_VIEWERS),
    *crud(MODULE_KEY, "impuesto", "impuestos", manage=_MANAGERS, view=_VIEWERS),
    # Incluye las variantes: son parte del producto.
    *crud(MODULE_KEY, "producto", "productos y sus variantes", manage=_MANAGERS, view=_VIEWERS),
)
