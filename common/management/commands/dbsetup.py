"""Crea los usuarios de la base y la base del entorno activo, si no existen."""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

from common.database import (
    MAINTENANCE_DATABASE,
    create_database,
    ensure_roles,
    supervisor_connection,
)


class Command(BaseCommand):
    help = (
        "Crea con el usuario supervisor los dos usuarios del sistema (lectura y "
        "actualización, y solo lectura) y la base del entorno activo. Se puede repetir."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        database = settings.DATABASE_NAME
        with supervisor_connection(MAINTENANCE_DATABASE, autocommit=True) as connection:
            ensure_roles(connection)
            created = create_database(connection, database)
        if created:
            self.stdout.write(self.style.SUCCESS(f"Base '{database}' creada."))
        else:
            self.stdout.write(f"La base '{database}' ya existía: no se tocó.")
