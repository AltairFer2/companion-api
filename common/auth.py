"""Quién hace una petición.

La identidad la verifica el módulo `iam`; aquí solo vive la forma del
resultado, para que la capa común y los demás módulos no dependan de él.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from rest_framework.exceptions import NotAuthenticated


@dataclass(frozen=True)
class Principal:
    """Una persona operando dentro de un negocio, con los permisos de su rol."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    session_id: uuid.UUID
    role_id: uuid.UUID
    permissions: frozenset[str]
    is_owner: bool = False
    device_id: uuid.UUID | None = None
    all_branches: bool = True
    branch_ids: frozenset[uuid.UUID] = field(default_factory=frozenset)

    # Lo que Django REST Framework espera de `request.user`.
    is_authenticated = True
    is_anonymous = False

    @property
    def pk(self) -> uuid.UUID:
        """Con esto Django REST Framework identifica a quien limita por intentos."""
        return self.user_id

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    def can_access_branch(self, branch_id: uuid.UUID) -> bool:
        return self.all_branches or branch_id in self.branch_ids


def principal_of(request: Any) -> Principal:
    """Quién hace la petición. Falla si la petición no trae una sesión válida."""
    principal = getattr(request, "user", None)
    if not isinstance(principal, Principal):
        raise NotAuthenticated()
    return principal
