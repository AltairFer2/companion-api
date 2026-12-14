"""Aplica o revierte las migraciones en SQL de la carpeta `migraciones/`."""

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from common.database import MigrationError, apply_pending, revert_last, supervisor_connection


class Command(BaseCommand):
    help = (
        "Aplica con el usuario supervisor las migraciones pendientes de migraciones/ "
        "y las registra en sis_migracion. Con --revertir deshace la última."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--revertir",
            action="store_true",
            help="Deshace la última migración aplicada con su archivo de reversa/.",
        )
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Obligatorio junto con --revertir: una reversa elimina tablas y sus datos.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["revertir"] and not options["confirmar"]:
            raise CommandError(
                "Revertir elimina estructura y datos. Repite el comando con --confirmar."
            )
        try:
            with supervisor_connection(settings.DATABASE_NAME) as connection:
                if options["revertir"]:
                    self._revert(connection)
                else:
                    self._apply(connection)
        except MigrationError as error:
            raise CommandError(str(error)) from error

    def _apply(self, connection: Any) -> None:
        applied = apply_pending(connection, settings.MIGRATIONS_DIR)
        if not applied:
            self.stdout.write("No hay migraciones pendientes.")
            return
        for migration in applied:
            self.stdout.write(self.style.SUCCESS(f"Aplicada {migration.path.name}"))

    def _revert(self, connection: Any) -> None:
        reverted = revert_last(connection, settings.MIGRATIONS_DIR)
        if reverted is None:
            self.stdout.write("No hay migraciones aplicadas.")
            return
        self.stdout.write(self.style.WARNING(f"Revertida {reverted.path.name}"))
