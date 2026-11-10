from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.locks import advisory_lock


class Command(BaseCommand):
    help = ("Uruchamia migracje pod blokadą w bazie - bezpieczne przy starcie wielu instancji naraz "
            "(pierwsza wykonuje migracje, pozostałe czekają i widzą, że nie ma już nic do zrobienia).")

    def handle(self, *args, **options):
        with advisory_lock('migrate', wait=True):
            call_command('migrate', interactive=False, verbosity=options.get('verbosity', 1))
