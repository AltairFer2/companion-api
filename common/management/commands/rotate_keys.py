"""Rota la llave que da la segunda capa de cifrado."""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from common import rotation


class Command(BaseCommand):
    help = (
        "Rota la llave de cifrado si ya cumplió los días configurados en la propiedad "
        "dias_rotacion_llave_cifrado. Con --ahora la rota sin esperar."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--ahora", action="store_true", help="Rota aunque todavía no toque.")
        parser.add_argument("--lote", type=int, default=rotation.DEFAULT_BATCH_SIZE)

    def handle(self, *args: Any, **options: Any) -> None:
        batch_size: int = options["lote"]
        result = (
            rotation.rotate(batch_size) if options["ahora"] else rotation.rotate_if_due(batch_size)
        )
        if result is None:
            self.stdout.write("Todavía no toca rotar la llave.")
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Rotación completada: {result.processed_records} registros vueltos a cifrar."
            )
        )
