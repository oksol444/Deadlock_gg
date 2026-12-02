"""Blokady PostgreSQL (advisory lock): zadanie wykonuje tylko jedna instancja. Na SQLite pomijane."""
import zlib
from contextlib import contextmanager

from django.db import connection


def _key(name):
    return zlib.crc32(f"deadlock:{name}".encode())


@contextmanager
def advisory_lock(name, wait=True):
    """True, jeśli blokada zdobyta. wait=False: nie czekaj."""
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
