"""Prepara el catálogo de los negocios ya registrados."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from common import tenancy
from common.constants import ORIGIN_SYSTEM
from modules.catalog import services as catalog
from modules.org import services as org


class Command(BaseCommand):
    help = (
        "Da a cada negocio el IVA y las categorías y marcas sugeridas de su giro que aún no "
        "tiene. Sirve para los negocios registrados antes de que existieran. Se puede repetir."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        added = 0
        with transaction.atomic(), tenancy.session(tenancy.SessionContext(origin=ORIGIN_SYSTEM)):
            businesses = org.all_business_ids()
            for business_id in businesses:
                with tenancy.as_tenant(business_id):
                    added += catalog.prepare_new_business(
                        org.get_business(business_id).business_type_id
                    )
        self.stdout.write(
            self.style.SUCCESS(f"{added} categorías y marcas nuevas en {len(businesses)} negocios.")
        )
