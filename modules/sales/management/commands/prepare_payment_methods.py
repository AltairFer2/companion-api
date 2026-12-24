"""Da sus formas de pago iniciales a los negocios ya registrados."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from common import tenancy
from common.constants import ORIGIN_SYSTEM
from modules.org import services as org
from modules.sales import services as sales


class Command(BaseCommand):
    help = (
        "Da las formas de pago iniciales a cada negocio que no tiene ninguna. Sirve para los "
        "negocios registrados antes de que nacieran con ellas. No repone ni reactiva las que "
        "un negocio inactivó. Se puede repetir."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        added = 0
        with transaction.atomic(), tenancy.session(tenancy.SessionContext(origin=ORIGIN_SYSTEM)):
            businesses = org.all_business_ids()
            for business_id in businesses:
                with tenancy.as_tenant(business_id):
                    added += sales.ensure_default_payment_methods()
        self.stdout.write(
            self.style.SUCCESS(f"{added} formas de pago nuevas en {len(businesses)} negocios.")
        )
