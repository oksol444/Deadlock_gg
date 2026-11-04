"""Synchronizacja lokalnej bazy z api.deadlock-api.com.

Funkcje przyjmują obiekt klienta (domyślnie core.deadlock_api.DeadlockAPI), dzięki czemu
w testach można podstawić fałszywe API bez dostępu do internetu.
"""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from .models import Build, Champion, Item, Summoner

HERO_TYPE_TO_ROLE = {
    'marksman': 'MARKSMAN',
    'mystic': 'MYSTIC',
    'brawler': 'BRAWLER',
    'assassin': 'ASSASSIN',
}
SLOT_TO_CHOICE = {'weapon': 'WEAPON', 'vitality': 'VITALITY', 'spirit': 'SPIRIT'}


def _dec(value):
    return Decimal(str(value)).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)


def _pct(part, whole):
    # max 100% (pole DecimalField(max_digits=4) i tak nie zmieści więcej)
    return _dec(min(part / whole * 100, 100)) if whole else Decimal('0.0')


def _cut(text, length):
    text = (text or '').strip()
    return text if len(text) <= length else text[:length - 1].rstrip() + '…'


# ---------------------------------------------------------------------------
# Bohaterowie + statystyki
# ---------------------------------------------------------------------------

@transaction.atomic
def sync_heroes(api, log=print):
    stats = {s['hero_id']: s for s in api.hero_stats()}
    # Bohaterowie "w rozwoju" też trafiają do bazy, jeśli są już grani w meczach (mają statystyki)
    heroes = [
        h for h in api.heroes()
        if h.get('player_selectable') and not h.get('disabled')
        and (not h.get('in_development') or stats.get(h['id'], {}).get('matches'))
    ]
    bans = {b['hero_id']: b for b in api.hero_ban_stats()}
    # W każdym meczu bierze udział 12 bohaterów -> liczba meczów = suma / 12
    total_games = sum(s.get('matches', 0) for s in stats.values()) / 12 or 0

    now = timezone.now()
    seen_ids = []
    for hero in heroes:
        hid = hero['id']
        seen_ids.append(hid)
        s = stats.get(hid, {})
        b = bans.get(hid, {})
        matches = s.get('matches', 0) or 0
        desc = hero.get('description') or {}
        images = hero.get('images') or {}

        champ = (Champion.objects.filter(hero_id=hid).first()
                 or Champion.objects.filter(name__iexact=hero['name']).first()
                 or Champion(hero_id=hid))
        champ.hero_id = hid
        champ.name = _cut(hero['name'], 50)
        champ.title = _cut(desc.get('role') or hero['name'], 255)
        champ.playstyle = desc.get('playstyle') or ''
        champ.lore = desc.get('lore') or ''
        champ.role = HERO_TYPE_TO_ROLE.get(hero.get('hero_type'), 'OTHER')
        champ.tags = _cut(', '.join(hero.get('tags') or []), 255)
        champ.complexity = hero.get('complexity')
        champ.image_url = images.get('icon_image_small_webp') or images.get('icon_image_small') or ''
        champ.matches = matches
        champ.winrate = _pct(s.get('wins', 0), matches)
        champ.pickrate = _pct(matches, total_games)
        champ.banrate = _pct(b.get('bans', 0), b.get('matches', 0))
        champ.avg_kills = _dec(s.get('total_kills', 0) / matches) if matches else 0
        champ.avg_deaths = _dec(s.get('total_deaths', 0) / matches) if matches else 0
        champ.avg_assists = _dec(s.get('total_assists', 0) / matches) if matches else 0
        champ.synced_at = now
        champ.save()

    log(f"Bohaterowie: zsynchronizowano {len(seen_ids)}")
    return seen_ids


# ---------------------------------------------------------------------------
# Przedmioty
# ---------------------------------------------------------------------------

@transaction.atomic
def sync_items(api, log=print):
    count = 0
    for raw in api.upgrade_items():
        if not raw.get('shopable') or raw.get('disabled'):
            continue
        slot = SLOT_TO_CHOICE.get(raw.get('item_slot_type'))
        if not slot or not raw.get('name'):
            continue
        item = (Item.objects.filter(api_id=raw['id']).first()
                or Item.objects.filter(name__iexact=raw['name']).first()
                or Item(api_id=raw['id']))
        item.api_id = raw['id']
        item.name = _cut(raw['name'], 80)
        item.slot_type = slot
        item.tier = raw.get('item_tier') or 1
        item.cost = raw.get('cost') or 0
        item.is_active_item = bool(raw.get('is_active_item'))
        item.image_url = raw.get('shop_image_webp') or raw.get('shop_image') or raw.get('image') or ''
        active = " | Aktywny" if item.is_active_item else ""
        item.stats_summary = _cut(f"{item.cost} Souls | Tier {item.tier}{active}", 150)
        item.save()
        count += 1
    log(f"Przedmioty: zsynchronizowano {count}")
    return count


# ---------------------------------------------------------------------------
# Buildy
# ---------------------------------------------------------------------------

def _build_from_api(entry, champion, items_by_api_id):
    hb = entry['hero_build']
    categories = (hb.get('details') or {}).get('mod_categories') or []

    ordered_items, steps = [], []
    for category in categories:
        names = []
        for mod in category.get('mods') or []:
            item = items_by_api_id.get(mod.get('ability_id'))
            if item:
                names.append(item.name)
                if item not in ordered_items:
                    ordered_items.append(item)
        if names:
            steps.append(f"{category.get('name') or 'Opcjonalne'}: {', '.join(names)}")

    build = (Build.objects.filter(api_build_id=hb['hero_build_id']).first()
             or Build(api_build_id=hb['hero_build_id']))
    build.champion = champion
    build.title = _cut(hb.get('name') or f"Build #{hb['hero_build_id']}", 200)
    build.creator_name = _cut(f"Steam #{hb.get('author_account_id')}", 60)
    build.favorites = entry.get('num_favorites') or 0
    build.winrate = None
    build.purchase_order = " → ".join(steps) or "Brak danych o kolejności zakupu."
    build.creator_notes = (hb.get('description') or '').strip()
    build.save()
    build.items.set(ordered_items)
    return build


def sync_builds(api, builds_per_hero=3, log=print):
    items_by_api_id = {i.api_id: i for i in Item.objects.exclude(api_id=None)}
    total = 0
    for champion in Champion.objects.exclude(hero_id=None):
        try:
            entries = api.hero_builds(champion.hero_id, limit=builds_per_hero)
        except Exception as exc:  # pojedynczy bohater nie przerywa całej synchronizacji
            log(f"  ! buildy {champion.name}: {exc}")
            continue
        with transaction.atomic():
            for entry in entries[:builds_per_hero]:
                _build_from_api(entry, champion, items_by_api_id)
                total += 1
    log(f"Buildy: zsynchronizowano {total}")
    return total


# ---------------------------------------------------------------------------
# Gracze (leaderboard + ranga + historia meczów)
# ---------------------------------------------------------------------------

REGION_TAGS = {'Europe': 'EU', 'NAmerica': 'NA', 'SAmerica': 'SA', 'Asia': 'ASIA', 'Oceania': 'OCE'}


def _rank_info(badge, ranks_by_tier):
    if not badge:
        return "Nieskalibrowany", ''
    tier, subrank = divmod(int(badge), 10)
    rank = ranks_by_tier.get(tier)
    if not rank:
        return f"Odznaka {badge}", ''
    images = rank.get('images') or {}
    image = images.get(f'large_subrank{subrank}_webp') or images.get('large_webp') or images.get('large') or ''
    return f"{rank['name']} {subrank}", image


def _summarize_matches(matches, heroes_by_id, recent=5):
    wins = sum(1 for m in matches if m.get('match_result') == m.get('player_team'))
    losses = len(matches) - wins
    parts = []
    for m in matches[:recent]:
        hero = heroes_by_id.get(m.get('hero_id'))
        result = 'W' if m.get('match_result') == m.get('player_team') else 'L'
        souls = round((m.get('net_worth') or 0) / 1000)
        minutes = round((m.get('match_duration_s') or 0) / 60)
        parts.append(
            f"{result} ({hero.name if hero else 'Bohater #%s' % m.get('hero_id')} – "
            f"{m.get('player_kills', 0)}/{m.get('player_deaths', 0)}/{m.get('player_assists', 0)}, "
            f"{souls}k Souls, {minutes} min)"
        )
    most_common = Counter(m.get('hero_id') for m in matches).most_common(1)
    main_hero = heroes_by_id.get(most_common[0][0]) if most_common else None
    return wins, losses, " | ".join(parts), main_hero


def sync_players(api, region='Europe', limit=20, history=100, log=print):
    ranks_by_tier = {r['tier']: r for r in api.ranks()}
    heroes_by_id = {c.hero_id: c for c in Champion.objects.exclude(hero_id=None)}
    entries = api.leaderboard(region).get('entries', [])[:limit]
    now = timezone.now()
    count = 0
    for entry in entries:
        ids = entry.get('possible_account_ids') or []
        if not ids:
            continue
        account_id = ids[0]
        try:
            rank = api.player_rank(account_id)
            matches = api.player_match_history(account_id)[:history]
        except Exception as exc:
            log(f"  ! gracz {entry.get('account_name')}: {exc}")
            continue

        tier, rank_image = _rank_info(rank.get('badge'), ranks_by_tier)
        wins, losses, summary, main_hero = _summarize_matches(matches, heroes_by_id)
        if not main_hero:
            main_hero = next((heroes_by_id.get(h) for h in entry.get('top_hero_ids') or [] if h in heroes_by_id), None)

        Summoner.objects.update_or_create(
            account_id=account_id,
            defaults={
                'name': _cut(entry.get('account_name') or f"Gracz {account_id}", 60),
                'tagline': REGION_TAGS.get(region, region[:10]),
                'tier': _cut(tier, 40),
                'rank_image_url': rank_image,
                'leaderboard_rank': entry.get('rank'),
                'wins': wins,
                'losses': losses,
                'main_champion': main_hero,
                'recent_matches_summary': summary,
                'synced_at': now,
            },
        )
        count += 1
    log(f"Gracze ({region}): zsynchronizowano {count}")
    return count


# ---------------------------------------------------------------------------

@transaction.atomic
def prune_local_data(log=print):
    """Usuwa przykładowe (nie pochodzące z API) dane z seed_data.py."""
    deleted = {
        'buildy': Build.objects.filter(api_build_id=None).delete()[0],
        'bohaterowie': Champion.objects.filter(hero_id=None).delete()[0],
        'przedmioty': Item.objects.filter(api_id=None).delete()[0],
        'gracze': Summoner.objects.filter(account_id=None).delete()[0],
    }
    log("Usunięto lokalne dane przykładowe: " + ", ".join(f"{k}={v}" for k, v in deleted.items()))
    return deleted
