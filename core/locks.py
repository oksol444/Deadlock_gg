"""Blokady między instancjami (PostgreSQL advisory locks).

Przy kilku serwerach w Auto Scaling Group te same zadania (migracje, synchronizacja z API)
mogłyby wystartować jednocześnie na każdej instancji. Blokada w bazie danych gwarantuje,
że zadanie wykona tylko jedna z nich. Na SQLite (lokalnie) blokada jest pomijana.
"""
import zlib
from contextlib import contextmanager

from django.db import connection


def _key(name):
    return zlib.crc32(f"deadlock:{name}".encode())  # stały numer blokady dla danej nazwy


@contextmanager
def advisory_lock(name, wait=True):
    """Zwraca True, jeśli blokada została zdobyta. wait=False -> nie czekaj, gdy zajęta."""
    if connection.vendor != 'postgresql':
        yield True
        return
    key = _key(name)
    with connection.cursor() as cursor:
        if wait:
            cursor.execute('SELECT pg_advisory_lock(%s)', [key])
            acquired = True
        else:
            cursor.execute('SELECT pg_try_advisory_lock(%s)', [key])
            acquired = cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(%s)', [key])
