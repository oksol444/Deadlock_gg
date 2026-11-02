# core/models.py
from django.db import models
from django.contrib.auth.models import User
from urllib.parse import quote
from PIL import Image
import os


class UserProfile(models.Model):
    """Rozszerzenie tabeli użytkowników o awatar przeskalowywany przez Pillow."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    summoner_name = models.CharField(max_length=60, blank=True, verbose_name="Nick gracza Deadlock")
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.avatar and os.path.exists(self.avatar.path):
            img = Image.open(self.avatar.path)
            if img.height > 128 or img.width > 128:
                img.thumbnail((128, 128))
                img.save(self.avatar.path)

    def __str__(self):
        return self.user.username


class Champion(models.Model):
    """Tabela Bohaterów (30 postaci Deadlocka, podział na 5 ról i wskaźniki WR%)."""
    ROLE_CHOICES = [
        ('CARRY', 'Gun Carry (DPS)'),
        ('SPIRIT', 'Spirit Caster (Burst)'),
        ('FRONTLINE', 'Frontline (Tank)'),
        ('FLANKER', 'Flanker (Roamer)'),
        ('SUPPORT', 'Support (Utility)'),
    ]

    name = models.CharField(max_length=50, unique=True, verbose_name="Bohater")
    title = models.CharField(max_length=100, verbose_name="Opis bohatera")
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, verbose_name="Rola")
    winrate = models.DecimalField(max_digits=4, decimal_places=1, verbose_name="Winrate (%)")
    pickrate = models.DecimalField(max_digits=4, decimal_places=1, default=15.0, verbose_name="Pickrate (%)")
    banrate = models.DecimalField(max_digits=4, decimal_places=1, default=5.0, verbose_name="Banrate (%)")
    ddragon_id = models.CharField(max_length=40, help_text="Identyfikator bohatera")
    custom_icon = models.ImageField(upload_to='champions/', blank=True, null=True)

    class Meta:
        ordering = ['-winrate', 'name']

    @property
    def icon_url(self):
        if self.custom_icon:
            return self.custom_icon.url
        bg_map = {
            'CARRY': 'd97724',      # Pomarańczowy (Weapon)
            'SPIRIT': '8e44ad',     # Fioletowy (Spirit)
            'FRONTLINE': '27ae60',  # Zielony (Vitality)
            'FLANKER': 'c0392b',    # Karmazynowy
            'SUPPORT': '2980b9',    # Błękitny
        }
        bg = bg_map.get(self.role, '34495e')
        return f"https://ui-avatars.com/api/?name={quote(self.name)}&background={bg}&color=fff&size=120&bold=true"

    @property
    def wr_category(self):
        if self.winrate > 55:
            return 'HIGH'      # > 55%
        elif self.winrate >= 45:
            return 'MEDIUM'    # 45-54.9%
        return 'LOW'           # < 45%

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.custom_icon and os.path.exists(self.custom_icon.path):
            img = Image.open(self.custom_icon.path)
            if img.height > 120 or img.width > 120:
                img.thumbnail((120, 120))
                img.save(self.custom_icon.path)

    def __str__(self):
        return f"{self.name} ({self.get_role_display()} - {self.winrate}%)"


class Item(models.Model):
    """Tabela Przedmiotów z The Curiosity Shop (Weapon / Vitality / Spirit)."""
    name = models.CharField(max_length=80, unique=True, verbose_name="Nazwa przedmiotu")
    ddragon_item_id = models.CharField(
        max_length=20,
        default="WEAPON",
        help_text="Kategoria: WEAPON, VITALITY lub SPIRIT"
    )
    stats_summary = models.CharField(max_length=150, blank=True, verbose_name="Koszt w Duszach i statystyki")

    @property
    def icon_url(self):
        color_map = {
            'WEAPON': 'e67e22',
            'VITALITY': '2ecc71',
            'SPIRIT': '9b59b6',
        }
        bg = color_map.get(self.ddragon_item_id.upper(), 'e67e22')
        return f"https://ui-avatars.com/api/?name={quote(self.name)}&background={bg}&color=fff&size=80&bold=true"

    def __str__(self):
        return f"{self.name} [{self.ddragon_item_id}]"


class Build(models.Model):
    """Tabela Buildów powiązanych z bohaterami i przedmiotami Deadlocka."""
    champion = models.ForeignKey(Champion, on_delete=models.CASCADE, related_name='builds')
    title = models.CharField(max_length=100, verbose_name="Nazwa buildu")
    creator_name = models.CharField(max_length=60, default="Eternus Guide", verbose_name="Twórca")
    winrate = models.DecimalField(max_digits=4, decimal_places=1, verbose_name="WR% buildu")
    items = models.ManyToManyField(Item, related_name='builds', blank=True)
    purchase_order = models.CharField(
        max_length=255,
        help_text="Kolejność zakupu za Dusze (Early Lane -> Mid Game -> Late Tier IV)"
    )
    creator_notes = models.TextField(verbose_name="Sugestie twórcy i taktyka na linii")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.champion.name} - {self.title} ({self.winrate}% WR)"


class Summoner(models.Model):
    """Profil gracza (Przywoływacza / Wysłannika Patrona) ze statystykami meczowymi."""
    name = models.CharField(max_length=60, unique=True, verbose_name="Nazwa gracza")
    tagline = models.CharField(max_length=10, default="EU1")
    tier = models.CharField(max_length=40, default="Eternus VI")
    lp = models.PositiveIntegerField(default=2450, verbose_name="Punkty rangi / MMR")
    wins = models.PositiveIntegerField(default=140)
    losses = models.PositiveIntegerField(default=95)
    main_champion = models.ForeignKey(Champion, on_delete=models.SET_NULL, null=True, blank=True)
    recent_matches_summary = models.TextField(
        default="Ostatnie mecze: W (Yellow Lane - 52k Souls) | W (Blue Lane - 44k Souls) | L (Orange Lane - 31k Souls)"
    )

    @property
    def winrate(self):
        total = self.wins + self.losses
        return round((self.wins / total) * 100, 1) if total > 0 else 0.0

    def __str__(self):
        return f"{self.name}#{self.tagline}"


class Comment(models.Model):
    """Tabela Komentarzy pod buildami bohaterów oraz na profilach graczy (CRUD)."""
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    build = models.ForeignKey(Build, on_delete=models.CASCADE, related_name='comments', null=True, blank=True)
    summoner = models.ForeignKey(Summoner, on_delete=models.CASCADE, related_name='comments', null=True, blank=True)
    content = models.TextField(verbose_name="Treść opinii")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Komentarz {self.author.username} ({self.created_at:%Y-%m-%d %H:%M})"


class ForumPost(models.Model):
    """Tabela Wpisów na forum dyskusyjnym poświęconym bohaterom i taktykom Deadlock (CRUD)."""
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='forum_posts')
    champion = models.ForeignKey(Champion, on_delete=models.SET_NULL, null=True, blank=True, related_name='forum_posts')
    title = models.CharField(max_length=140, verbose_name="Tytuł wątku")
    content = models.TextField(verbose_name="Treść wpisu")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.author.username})"