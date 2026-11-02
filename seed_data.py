# seed_data.py
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'opgg_project.settings')
django.setup()

from django.contrib.auth.models import User
from core.models import Champion, Item, Build, Summoner, ForumPost

Build.objects.all().delete()
Champion.objects.all().delete()
Item.objects.all().delete()
Summoner.objects.all().delete()
ForumPost.objects.all().delete()

# 1. Konta testowe (Administrator i Zalogowany Użytkownik)
admin_user, created = User.objects.get_or_create(
    username='admin',
    defaults={'email': 'admin@deadlock.local', 'is_staff': True, 'is_superuser': True}
)
if created:
    admin_user.set_password('Admin1234!')
    admin_user.save()

demo_user, created = User.objects.get_or_create(
    username='gracz_deadlock',
    defaults={'email': 'gracz@deadlock.local'}
)
if created:
    demo_user.set_password('Gracz1234!')
    demo_user.save()

# 2. Przedmioty z The Curiosity Shop (Weapon, Vitality, Spirit)
items_data = [
    ("Glass Cannon", "WEAPON", "6200 Souls | +70% Obrażeń od broni, -15% Max HP"),
    ("Ricochet", "WEAPON", "6200 Souls | Pociski rykoszetują w 2 pobliskich wrogów"),
    ("Tesla Bullets", "WEAPON", "3000 Souls | +14% Szybkostrzelności, obrażenia elektryczne"),
    ("Leech", "VITALITY", "6200 Souls | +35% Spirit & Bullet Lifesteal, +175 HP"),
    ("Colossus", "VITALITY", "6200 Souls | +600 HP, aktywacja: +40% Odporności na kule i ducha"),
    ("Boundless Spirit", "SPIRIT", "6200 Souls | +60 Mocy Ducha (Spirit Power), +300 HP"),
    ("Mystic Reverb", "SPIRIT", "6200 Souls | Imbue: 40% spowolnienia i obrażenia obszarowe Spirit"),
    ("Rescue Beam", "VITALITY", "3000 Souls | Leczy sojusznika o 26% Max HP i przyciąga go"),
]
items = [
    Item.objects.create(name=name, ddragon_item_id=cat, stats_summary=stats)
    for name, cat, stats in items_data
]

# 3. 30 Bohaterów Deadlocka (po 6 na każdą z 5 ról, zróżnicowane progi WR%: >55%, 45-54%, <45%)
champions_data = [
    # CARRY - Gun Carry / DPS (6)
    ("Haze", "Agentka OSIC usypiająca cel i siejąca spustoszenie serią kul", "CARRY", 56.5, 28.4, 19.2, "Haze"),
    ("Wraith", "Mistrzyni kart telekinetycznych i szybkostrzelnego automatu", "CARRY", 55.4, 22.1, 8.5, "Wraith"),
    ("Vindicta", "Snajperka eliminująca rannych wrogów z powietrza", "CARRY", 51.6, 24.0, 11.3, "Vindicta"),
    ("Infernus", "Podpalający strzelec z obrażeniami okresowymi Afterburn", "CARRY", 49.8, 21.5, 6.4, "Infernus"),
    ("Vyper", "Mobilny strzelec ślizgający się pod ogniem przeciwnika", "CARRY", 47.4, 12.3, 4.1, "Vyper"),
    ("Grey Talon", "Łucznik dalekiego zasięgu z pułapkami i sową zwiadowczą", "CARRY", 43.9, 10.2, 2.5, "GreyTalon"),

    # SPIRIT - Spirit Caster / Burst (6)
    ("Seven", "Przewodnik burzy elektrycznej z obszarowym Storm Cloud", "SPIRIT", 56.8, 31.0, 16.0, "Seven"),
    ("Pocket", "Uciekinier z zaczarowaną walizką i obrażeniami Affliction", "SPIRIT", 55.7, 17.8, 12.4, "Pocket"),
    ("Lady Geist", "Arystokratka wysysająca życie i zamieniająca pasek HP", "SPIRIT", 51.2, 16.5, 5.8, "LadyGeist"),
    ("Yamato", "Szermierz posługujący się mocą Shadow Transformation", "SPIRIT", 49.1, 14.9, 9.0, "Yamato"),
    ("Sinclair", "Iluzjonista zamieniający przeciwników i kopiujący ulti", "SPIRIT", 46.8, 11.0, 4.7, "Sinclair"),
    ("Paradox", "Manipulatorka czasem z karabinem kinetycznym i Time Swap", "SPIRIT", 44.2, 9.5, 3.1, "Paradox"),

    # FRONTLINE - Frontline / Tank (6)
    ("Abrams", "Detektyw z piekielną księgą, szarżą i wysoką regeneracją", "FRONTLINE", 56.3, 25.6, 18.0, "Abrams"),
    ("Shiv", "Bezwzględny wojownik odraczający otrzymywane obrażenia", "FRONTLINE", 55.2, 19.4, 14.2, "Shiv"),
    ("Mo & Krill", "Podziemny duet zakopujący się i unieruchamiający cel", "FRONTLINE", 52.0, 15.3, 7.6, "MoAndKrill"),
    ("Warden", "Nieustępliwy alchemik-stróż prawa z klatką wiążącą", "FRONTLINE", 49.5, 14.1, 4.2, "Warden"),
    ("Wrecker", "Ciężkozbrojny niszczyciel pochłaniający wrogów na linii", "FRONTLINE", 47.1, 8.4, 2.9, "Wrecker"),
    ("Fathom", "Głębinowy drapieżnik regenerujący pancerz w zwarciu", "FRONTLINE", 43.5, 7.2, 1.8, "Fathom"),

    # FLANKER - Flanker / Roamer (6)
    ("Lash", "Arogancki mistrz bata atakujący z dużych wysokości", "FLANKER", 56.1, 23.8, 13.5, "Lash"),
    ("Calico", "Skrytobójczyni wykorzystująca cienie i zwinnego kota Ava", "FLANKER", 55.3, 16.2, 10.1, "Calico"),
    ("Holliday", "Szeryf z liną skokową, wybuchowymi beczkami i lassem", "FLANKER", 50.7, 15.0, 6.8, "Holliday"),
    ("Mirage", "Wojownik dżina teleportujący się po mapie z Djinn's Mark", "FLANKER", 48.9, 17.4, 8.2, "Mirage"),
    ("Raven", "Zwiadowca z parasolem taktycznym uderzający z flanki", "FLANKER", 46.5, 8.9, 2.3, "Raven"),
    ("Trapper", "Specjalista od stref kontroli i sieci spowalniających", "FLANKER", 44.0, 6.8, 1.5, "Trapper"),

    # SUPPORT - Support / Utility (6)
    ("Dynamo", "Profesor kontrolujący pole bitwy za pomocą Singularity", "SUPPORT", 56.0, 20.5, 11.9, "Dynamo"),
    ("Kelvin", "Odkrywca tworzący lodowe ścieżki i kopułę Frozen Shelter", "SUPPORT", 55.5, 14.8, 7.4, "Kelvin"),
    ("Ivy", "Gargulec ratujący sojuszników z powietrza w Air Drop", "SUPPORT", 51.9, 18.2, 5.1, "Ivy"),
    ("Bebop", "Konstrukt ze złomowiska z hakiem przyciągającym i bombą", "SUPPORT", 49.4, 22.7, 15.6, "Bebop"),
    ("Viscous", "Psychiczny ukwiał zamykający sojuszników w ochronnym The Cube", "SUPPORT", 47.8, 11.6, 4.0, "Viscous"),
    ("McGinnis", "Inżynier stawiająca wieżyczki obronne i ścianę spektralną", "SUPPORT", 43.1, 12.0, 3.8, "McGinnis"),
]

for name, title, role, wr, pr, br, ddragon_id in champions_data:
    champ = Champion.objects.create(
        name=name, title=title, role=role, winrate=wr, pickrate=pr, banrate=br, ddragon_id=ddragon_id
    )
    build = Build.objects.create(
        champion=champ,
        title=f"Eternus {champ.get_role_display()} Build - Curiosities Meta",
        creator_name="Deadlock.GG Pro Tracker",
        winrate=min(round(wr + 2.3, 1), 65.0),
        purchase_order="500 Souls (Early Lane) -> 1250 Souls (Mid Core) -> 3000 Souls (Flex Slot) -> 6200 Souls (Tier IV Power Spike)",
        creator_notes=(
            f"Zbieraj Dusze (Souls) z dobijania pomarańczowych kul na linii. "
            f"Po odblokowaniu pierwszego Flex Slotu z 3 Guardianów przejdź do agresywnego roamingu jako {champ.name}."
        ),
    )
    build.items.set(items[:5])

# 4. Przykładowi Gracze Deadlocka i Wątek na Forum
abrams = Champion.objects.get(name="Abrams")
haze = Champion.objects.get(name="Haze")
seven = Champion.objects.get(name="Seven")

Summoner.objects.create(
    name="MikaelS",
    tagline="EU1",
    tier="Eternus VI",
    lp=3120,
    wins=245,
    losses=150,
    main_champion=abrams,
    recent_matches_summary="Ostatnie 5 meczów: W (Yellow Lane - 58k Souls, 14/2/19) | W (Blue Lane - 49k Souls, 11/3/15) | W (Purple Lane - 51k Souls)"
)
Summoner.objects.create(
    name="Shroud",
    tagline="NA1",
    tier="Ascendant V",
    lp=2640,
    wins=190,
    losses=142,
    main_champion=haze,
    recent_matches_summary="Ostatnie 5 meczów: W (Orange Lane - 62k Souls, 19/4/8) | L (Yellow Lane - 38k Souls, 7/6/9) | W (Blue Lane - 54k Souls)"
)

ForumPost.objects.create(
    title="Jak kontrować Storm Cloud u Sevena w późnej fazie gry?",
    author=demo_user,
    champion=seven,
    content="Kupujcie Knockdown (3000 Souls) albo Curse (6200 Souls) w drzewku Spirit – przerywa jego superumiejętność natychmiast po aktywacji."
)

print("Pomyślnie załadowano 30 bohaterów Deadlocka, przedmioty, buildy, graczy oraz konta testowe!")