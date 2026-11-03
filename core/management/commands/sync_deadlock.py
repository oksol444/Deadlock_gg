from django.core.management.base import BaseCommand, CommandError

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

    def handle(self, *args, **opts):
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
