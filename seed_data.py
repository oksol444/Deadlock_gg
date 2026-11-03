# seed_data.py
"""Konta testowe + przykładowe wątki na forum.

Dane gry (bohaterowie, statystyki, przedmioty, buildy, gracze) pobiera komenda:
    python manage.py sync_deadlock
Ten skrypt uruchamia ją automatycznie, jeśli w bazie nie ma jeszcze bohaterów z API.
"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'opgg_project.settings')
django.setup()

from django.contrib.auth.models import User
from django.core.management import call_command
from core.models import Champion, ForumPost, ForumReply, UserProfile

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

for u in (admin_user, demo_user):
    UserProfile.objects.get_or_create(user=u)

# 2. Dane z api.deadlock-api.com
if not Champion.objects.exclude(hero_id=None).exists():
    print("Pobieram dane z api.deadlock-api.com (może to potrwać 1-2 minuty)...")
    try:
        call_command('sync_deadlock')
    except Exception as exc:
        print(f"Nie udało się pobrać danych z API: {exc}")

# 3. Przykładowe wątki na forum z odpowiedziami
if not ForumPost.objects.exists():
    seven = Champion.objects.filter(name="Seven").first()
    abrams = Champion.objects.filter(name="Abrams").first()

    post = ForumPost.objects.create(
        title="Jak kontrować Storm Cloud u Sevena w późnej fazie gry?",
        author=demo_user,
        champion=seven,
        content="Kupujcie Knockdown albo Curse w drzewku Spirit – przerywa jego superumiejętność natychmiast po aktywacji."
    )
    ForumReply.objects.create(post=post, author=admin_user,
                              content="Dobrze działa też Debuff Remover i stanie poza zasięgiem chmury – Seven musi stać w miejscu.")
    ForumReply.objects.create(post=post, author=demo_user,
                              content="Dzięki! Sprawdzę Debuff Remover w następnym meczu.")

    ForumPost.objects.create(
        title="Abrams – Siphon Life czy Shoulder Charge na start?",
        author=admin_user,
        champion=abrams,
        content="Jaką kolejność umiejętności polecacie na linii solo przeciwko strzelcom?"
    )

print("Seed zakończony. Konta: admin / Admin1234!, gracz_deadlock / Gracz1234!")
