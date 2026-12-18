"""Permisos que declara el módulo `finance`.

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
)

MODULE_KEY = "finanzas"
PAY = "abonar"
CANCEL = "cancelar"

_DECIDERS = (ROLE_ADMIN, ROLE_MANAGER)

PERMISSIONS: tuple[Permission, ...] = (
    Permission(
        MODULE_KEY,
        "credito",
        VIEW,
        "Ver créditos y sus tickets",
        (*_DECIDERS, ROLE_CASHIER, ROLE_VIEWER),
    ),
    # Vender a crédito lo permite la venta; otorgar un crédito directo es una decisión de riesgo.
    Permission(MODULE_KEY, "credito", CREATE, "Otorgar créditos directos", _DECIDERS),
    Permission(MODULE_KEY, "credito", PAY, "Registrar abonos", (*_DECIDERS, ROLE_CASHIER)),
    # Un crédito no se edita: sin abonos, se cancela.
    Permission(MODULE_KEY, "credito", CANCEL, "Cancelar créditos sin abonos", _DECIDERS),
)
