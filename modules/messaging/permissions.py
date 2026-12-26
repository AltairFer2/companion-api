"""Permisos que declara el módulo `messaging`.

Las claves van en español, como se guardan en la base: `modulo.recurso.accion`.
"""

from common.permissions import (
    EDIT,
    ROLE_ADMIN,
    ROLE_CASHIER,
    ROLE_MANAGER,
    ROLE_VIEWER,
    VIEW,
    Permission,
)

MODULE_KEY = "mensajeria"
SEND = "enviar"
# Reenviar es del ticket; consultar, de sus envíos.
SEND_TICKET = f"ticket.{SEND}"

_SENDERS = (ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER)

PERMISSIONS: tuple[Permission, ...] = (
    Permission(MODULE_KEY, "plantilla", VIEW, "Ver la plantilla del ticket", (ROLE_ADMIN,)),
    Permission(MODULE_KEY, "plantilla", EDIT, "Editar la plantilla del ticket", (ROLE_ADMIN,)),
    Permission(MODULE_KEY, "ticket", SEND, "Reenviar tickets por WhatsApp", _SENDERS),
    Permission(MODULE_KEY, "envio", VIEW, "Ver los envíos de tickets", (*_SENDERS, ROLE_VIEWER)),
)
