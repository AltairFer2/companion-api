"""Cómo se escriben el dinero y las fechas en los textos para una persona."""

from datetime import datetime
from decimal import Decimal

from django.utils import timezone

DATE_FORMAT = "%d/%m/%Y"
DATE_TIME_FORMAT = f"{DATE_FORMAT} %H:%M"


def money(value: Decimal) -> str:
    return f"${value:,.2f}"


def local_date_time(value: datetime) -> str:
    return timezone.localtime(value).strftime(DATE_TIME_FORMAT)
