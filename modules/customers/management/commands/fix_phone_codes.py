"""Agrega la lada de México a los teléfonos que se guardaron sin ella."""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction

from common import tenancy
from common.constants import ORIGIN_SYSTEM
from modules.customers import services as customers


class Command(BaseCommand):
    help = (
        "Cuenta los teléfonos de clientes guardados como +5512345678, sin la lada de México. "
        "Por omisión solo cuenta y no cambia nada; con --confirmar los deja como "
        "+525512345678. Un número completo de otro país con diez dígitos (Dinamarca, Noruega, "
        "Singapur) se ve igual: revisa el conteo antes de confirmar. Se puede repetir."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Corrige los teléfonos. Sin esta opción solo se cuentan.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        fix: bool = options["confirmar"]
        reviewed = found = 0
        with transaction.atomic(), tenancy.session(tenancy.SessionContext(origin=ORIGIN_SYSTEM)):
            for tenant_id in tenancy.all_tenant_ids():
                with tenancy.as_tenant(tenant_id):
                    review = customers.review_phone_codes(fix=fix)
                reviewed += review.reviewed
                found += review.without_country_code
        # Solo cantidades: un teléfono nunca se imprime.
        if fix:
            self.stdout.write(self.style.SUCCESS(f"{found} de {reviewed} teléfonos corregidos."))
        else:
            self.stdout.write(
                f"{found} de {reviewed} teléfonos sin lada de México. No se cambió nada: "
                "para corregirlos, repite el comando con --confirmar."
            )
