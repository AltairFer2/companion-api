"""Permisos que declara el módulo `customers`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import (
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    Permission,
    crud,
)

MODULE_KEY = "clientes"

PERMISSIONS: tuple[Permission, ...] = (
    # Quien vende da de alta al cliente en el mostrador.
    *crud(
        MODULE_KEY,
        "cliente",
        "clientes",
        manage=(ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER),
        view=(ROLE_VIEWER,),
    ),
)
