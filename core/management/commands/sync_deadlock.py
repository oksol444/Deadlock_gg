from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max
from django.utils import timezone

from core.locks import advisory_lock
from core.models import Champion

from core.deadlock_api import DeadlockAPI, DeadlockAPIError
from core import sync


class Command(BaseCommand):
    help = ("Pobiera bohaterów, statystyki (30 dni), przedmioty, buildy i ranking graczy "
            "z https://api.deadlock-api.com i zapisuje je w bazie.")

    def add_arguments(self, parser):
        parser.add_argument('--only', nargs='+', choices=['heroes', 'items', 'builds', 'players'],
                            help="Synchronizuj tylko wybrane sekcje.")
        parser.add_argument('--builds-per-hero', type=int, default=3)
        parser.add_argument('--players', type=int, default=20, help="Ilu graczy z rankingu pobrać.")
        parser.add_argument('--region', default='Europe',
                            choices=['Europe', 'Asia', 'NAmerica', 'SAmerica', 'Oceania'])
        parser.add_argument('--keep-local', action='store_true',
                            help="Nie usuwaj przykładowych danych z seed_data.py.")
        parser.add_argument('--max-age-hours', type=float, default=None,
                            help="Pomiń, jeśli dane zsynchronizowano w ciągu ostatnich N godzin "
                                 "(przydatne przy zadaniu cyklicznym na wielu instancjach).")

    def handle(self, *args, **opts):
        # Tylko jedna instancja naraz; pozostałe od razu kończą.
        with advisory_lock('sync_deadlock', wait=False) as acquired:
            if not acquired:
                self.stdout.write("Synchronizacja trwa już na innej instancji - pomijam.")
                return
            if opts['max_age_hours'] is not None:
                last = Champion.objects.aggregate(t=Max('synced_at'))['t']
                if last and timezone.now() - last < timedelta(hours=opts['max_age_hours']):
                    self.stdout.write(f"Dane są aktualne (ostatnia synchronizacja: {last:%Y-%m-%d %H:%M}) - pomijam.")
                    return
            self._sync(opts)

    def _sync(self, opts):
        api = DeadlockAPI()
        sections = opts['only'] or ['heroes', 'items', 'builds', 'players']
        log = lambda msg: self.stdout.write(msg)

        try:
            if 'heroes' in sections:
                sync.sync_heroes(api, log=log)
            if 'items' in sections:
                sync.sync_items(api, log=log)
            if not opts['keep_local'] and not opts['only']:
                sync.prune_local_data(log=log)
            if 'builds' in sections:
                sync.sync_builds(api, builds_per_hero=opts['builds_per_hero'], log=log)
            if 'players' in sections:
                sync.sync_players(api, region=opts['region'], limit=opts['players'], log=log)
        except DeadlockAPIError as exc:
            raise CommandError(f"Błąd API Deadlocka: {exc}")

        self.stdout.write(self.style.SUCCESS("Synchronizacja z api.deadlock-api.com zakończona."))
