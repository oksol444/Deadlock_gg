"""Minimalny klient publicznego API https://api.deadlock-api.com (bez dodatkowych zależności).

Dokumentacja endpointów: https://api.deadlock-api.com/openapi.json
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.deadlock-api.com"
USER_AGENT = "DeadlockGG-Django-Prototype/1.0"


class DeadlockAPIError(Exception):
    pass


class DeadlockAPI:
    def __init__(self, base_url=BASE_URL, timeout=60, retries=2, pause=0.25):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.retries = retries
        self.pause = pause  # krótka przerwa między zapytaniami, żeby nie obciążać API

    def get(self, path, **params):
        params = {k: v for k, v in params.items() if v is not None}
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        })
        last_error = None
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode('utf-8'))
                time.sleep(self.pause)
                return data
            except urllib.error.HTTPError as exc:
                last_error = exc
                # 429 / 5xx – spróbuj ponownie, pozostałe błędy zwróć od razu
                if exc.code != 429 and exc.code < 500:
                    break
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = exc
            time.sleep(1.5 * (attempt + 1))
        raise DeadlockAPIError(f"GET {url} nie powiodło się: {last_error}")

    # --- Zasoby gry -------------------------------------------------------
    def heroes(self):
        return self.get("/v1/assets/heroes", only_active="true")

    def upgrade_items(self):
        return self.get("/v1/assets/items/by-type/upgrade")

    def ranks(self):
        return self.get("/v1/assets/ranks")

    # --- Statystyki (domyślnie ostatnie 30 dni) ------------------------------
    def hero_stats(self):
        return self.get("/v1/analytics/hero-stats")

    def hero_ban_stats(self):
        return self.get("/v1/analytics/hero-ban-stats")

    # --- Buildy -------------------------------------------------------------
    def hero_builds(self, hero_id, limit=3):
        return self.get(
            "/v1/builds", hero_id=hero_id, limit=limit,
            sort_by="favorites", sort_direction="desc", only_latest="true",
        )

    # --- Gracze -------------------------------------------------------------
    def leaderboard(self, region="Europe"):
        return self.get(f"/v1/leaderboard/{region}")

    def player_rank(self, account_id):
        return self.get(f"/v1/players/{account_id}/rank")

    def player_match_history(self, account_id):
        return self.get(f"/v1/players/{account_id}/match-history")
