"""La base y la API trabajan siempre en UTC-6, sin horario de verano."""

from datetime import timedelta

import pytest
from django.conf import settings
from django.db import connection
from django.utils import timezone

UTC_MINUS_6 = timedelta(hours=-6)
FIXED_ZONE = "Etc/GMT+6"


def test_api_runs_in_utc_minus_6() -> None:
    assert settings.TIME_ZONE == FIXED_ZONE
    assert settings.USE_TZ is True
    assert timezone.localtime().utcoffset() == UTC_MINUS_6
    assert settings.CELERY_TIMEZONE == FIXED_ZONE


@pytest.mark.django_db
def test_database_connection_runs_in_utc_minus_6() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SHOW timezone")
        zone = cursor.fetchone()[0]
        cursor.execute("SELECT now(), to_char(now(), 'TZH:TZM')")
        now, offset = cursor.fetchone()

    assert zone == FIXED_ZONE
    assert offset == "-06:00"
    assert now.utcoffset() in (UTC_MINUS_6, timedelta(0))


@pytest.mark.django_db
def test_database_itself_is_fixed_to_utc_minus_6() -> None:
    """Aunque alguien se conecte sin la API, la base responde en UTC-6."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT configuracion.setconfig
            FROM pg_db_role_setting AS configuracion
            JOIN pg_database AS base ON base.oid = configuracion.setdatabase
            WHERE base.datname = current_database() AND configuracion.setrole = 0
            """
        )
        row = cursor.fetchone()

    assert row is not None
    assert f"TimeZone={FIXED_ZONE}" in row[0]


@pytest.mark.django_db
def test_the_zone_has_no_daylight_saving() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT to_char(timestamptz '2026-01-15 12:00+00', 'TZH'), "
            "to_char(timestamptz '2026-07-15 12:00+00', 'TZH')"
        )
        winter, summer = cursor.fetchone()

    assert winter == summer == "-06"
