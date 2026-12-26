"""Candados que duran lo que la transacción."""

from django.db import connection


def lock_for_transaction(name: str) -> None:
    """Hace que las transacciones que piden el mismo nombre pasen de una en una."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [name])
