"""Carga a la base los permisos que declara cada módulo."""

from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction

from common import tenancy
from common.constants import ORIGIN_SYSTEM
from modules.iam import services as iam
from modules.org import services as org


class Command(BaseCommand):
    help = (
        "Deja sis_permiso igual a lo que declaran los módulos y actualiza los seis "
        "roles iniciales de cada negocio. Se puede repetir."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        with transaction.atomic(), tenancy.session(tenancy.SessionContext(origin=ORIGIN_SYSTEM)):
            catalog = iam.sync_permission_catalog()
            businesses = org.all_business_ids()
            for business_id in businesses:
                with tenancy.as_tenant(business_id):
                    iam.sync_system_roles(catalog)
        self.stdout.write(
            self.style.SUCCESS(f"{len(catalog)} permisos en {len(businesses)} negocios.")
        )
