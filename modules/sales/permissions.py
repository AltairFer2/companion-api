"""Permisos que declara el módulo `sales`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import (
    CREATE,
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    VIEW,
    Permission,
    crud,
)

MODULE_KEY = "ventas"
CANCEL = "cancelar"

_SELLERS = (ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER)

PERMISSIONS: tuple[Permission, ...] = (
    Permission(MODULE_KEY, "venta", VIEW, "Ver ventas", (*_SELLERS, ROLE_VIEWER)),
    Permission(MODULE_KEY, "venta", CREATE, "Registrar ventas", _SELLERS),
    # Una venta no se edita ni se inactiva: solo se cancela.
    Permission(MODULE_KEY, "venta", CANCEL, "Cancelar ventas", (ROLE_ADMIN, ROLE_MANAGER)),
    *crud(
        MODULE_KEY,
        "metodo_pago",
        "formas de pago",
        manage=(ROLE_ADMIN,),
        view=(ROLE_MANAGER, ROLE_CASHIER, ROLE_VIEWER),
    ),
)
