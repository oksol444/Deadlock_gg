from django.contrib.auth.models import User
from django.contrib.contenttypes.fields import GenericForeignKey, GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count
from io import BytesIO
from urllib.parse import quote

from django.core.files.base import ContentFile
from PIL import Image


def shrink_uploaded_image(field, max_px):
    """Zmniejsza NOWO wgrany obraz przed zapisem (Pillow).

    Działa niezależnie od magazynu plików (dysk lokalny lub S3) - nie używa ścieżek na dysku,
    a plik trafia do magazynu tylko raz, już przeskalowany.
    """
    if not field or getattr(field, '_committed', True):
        return  # brak pliku albo plik już zapisany wcześniej - nic do zrobienia
    field.seek(0)
    img = Image.open(field)
    if img.width <= max_px and img.height <= max_px:
        field.seek(0)
        return
    fmt = img.format or 'PNG'
    img.thumbnail((max_px, max_px))
    buffer = BytesIO()
    img.save(buffer, format=fmt)
    field.save(field.name, ContentFile(buffer.getvalue()), save=False)


class UserProfile(models.Model):
    """Rozszerzenie tabeli użytkowników o awatar przeskalowywany przez Pillow."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    summoner_name = models.CharField(max_length=60, blank=True, verbose_name="Nick gracza Deadlock")
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)

    def save(self, *args, **kwargs):
        shrink_uploaded_image(self.avatar, 128)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.user.username


# ---------------------------------------------------------------------------
# Reakcje (emoji) – wspólne dla komentarzy, wątków i odpowiedzi na forum
# ---------------------------------------------------------------------------

class Reaction(models.Model):
    """Reakcja emoji użytkownika na dowolny obiekt (komentarz, wątek, odpowiedź)."""
    KIND_CHOICES = [
        ('like', '👍'),
        ('love', '❤️'),
        ('funny', '😂'),
        ('wow', '😮'),
        ('angry', '😡'),
    ]
    EMOJI = dict(KIND_CHOICES)

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reactions')
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    target = GenericForeignKey('content_type', 'object_id')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'content_type', 'object_id', 'kind'],
                name='unique_reaction_per_user_kind',
            ),
        ]
        indexes = [models.Index(fields=['content_type', 'object_id'])]

    def __str__(self):
        return f"{self.user.username} {self.EMOJI.get(self.kind, self.kind)} {self.content_type.model}#{self.object_id}"


class Champion(models.Model):
    """Bohaterowie Deadlocka synchronizowani z api.deadlock-api.com."""
    ROLE_CHOICES = [
        ('MARKSMAN', 'Marksman (Strzelec)'),
        ('MYSTIC', 'Mystic (Spirit)'),
        ('BRAWLER', 'Brawler (Frontline)'),
        ('ASSASSIN', 'Assassin (Flanker)'),
        ('OTHER', 'Support / inna'),
    ]

    hero_id = models.PositiveIntegerField(unique=True, null=True, blank=True, verbose_name="ID bohatera w API")
    name = models.CharField(max_length=50, unique=True, verbose_name="Bohater")
    title = models.CharField(max_length=255, verbose_name="Opis bohatera")
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, verbose_name="Rola")
    playstyle = models.TextField(blank=True, verbose_name="Styl gry")
    lore = models.TextField(blank=True, verbose_name="Historia")
    tags = models.CharField(max_length=255, blank=True, verbose_name="Tagi")
    complexity = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="Złożoność (1-3)")
    image_url = models.URLField(max_length=400, blank=True, verbose_name="Ikona z API")
    winrate = models.DecimalField(max_digits=4, decimal_places=1, verbose_name="Winrate (%)")
    pickrate = models.DecimalField(max_digits=4, decimal_places=1, default=0, verbose_name="Pickrate (%)")
    banrate = models.DecimalField(max_digits=4, decimal_places=1, default=0, verbose_name="Banrate (%)")
    matches = models.PositiveIntegerField(default=0, verbose_name="Mecze (30 dni)")
    avg_kills = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    avg_deaths = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    avg_assists = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    custom_icon = models.ImageField(upload_to='champions/', blank=True, null=True)
    synced_at = models.DateTimeField(null=True, blank=True, verbose_name="Ostatnia synchronizacja")

    class Meta:
        ordering = ['-winrate', 'name']

    @property
    def icon_url(self):
        if self.custom_icon:
            return self.custom_icon.url
        if self.image_url:
            return self.image_url
        bg_map = {
            'MARKSMAN': 'd97724',
            'MYSTIC': '8e44ad',
            'BRAWLER': '27ae60',
            'ASSASSIN': 'c0392b',
        }
        bg = bg_map.get(self.role, '34495e')
        return f"https://ui-avatars.com/api/?name={quote(self.name)}&background={bg}&color=fff&size=120&bold=true"

    @property
    def wr_category(self):
        if self.winrate > 55:
            return 'HIGH'      # > 55%
        elif self.winrate >= 45:
            return 'MEDIUM'    # 45-55%
        return 'LOW'           # < 45%

    @property
    def kda(self):
        return f"{self.avg_kills} / {self.avg_deaths} / {self.avg_assists}"

    def save(self, *args, **kwargs):
        shrink_uploaded_image(self.custom_icon, 120)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.get_role_display()} - {self.winrate}%)"


class Item(models.Model):
    """Przedmioty z The Curiosity Shop (Weapon / Vitality / Spirit) z API."""
    SLOT_CHOICES = [
        ('WEAPON', 'Weapon'),
        ('VITALITY', 'Vitality'),
        ('SPIRIT', 'Spirit'),
    ]

    api_id = models.BigIntegerField(unique=True, null=True, blank=True, verbose_name="ID przedmiotu w API")
    name = models.CharField(max_length=80, unique=True, verbose_name="Nazwa przedmiotu")
    slot_type = models.CharField(max_length=10, choices=SLOT_CHOICES, default='WEAPON', verbose_name="Kategoria")
    tier = models.PositiveSmallIntegerField(default=1, verbose_name="Tier")
    cost = models.PositiveIntegerField(default=0, verbose_name="Koszt (Souls)")
    is_active_item = models.BooleanField(default=False, verbose_name="Przedmiot aktywny")
    image_url = models.URLField(max_length=400, blank=True)
    stats_summary = models.CharField(max_length=150, blank=True, verbose_name="Koszt w Duszach i statystyki")

    class Meta:
        ordering = ['slot_type', 'tier', 'name']

    @property
    def icon_url(self):
        if self.image_url:
            return self.image_url
        color_map = {'WEAPON': 'e67e22', 'VITALITY': '2ecc71', 'SPIRIT': '9b59b6'}
        bg = color_map.get(self.slot_type, 'e67e22')
        return f"https://ui-avatars.com/api/?name={quote(self.name)}&background={bg}&color=fff&size=80&bold=true"

    def __str__(self):
        return f"{self.name} [{self.slot_type} T{self.tier}]"


class Build(models.Model):
    """Buildy bohaterów – pobierane z oficjalnego systemu buildów gry (przez API)."""
    api_build_id = models.PositiveIntegerField(unique=True, null=True, blank=True, verbose_name="ID buildu w grze")
    champion = models.ForeignKey(Champion, on_delete=models.CASCADE, related_name='builds')
    title = models.CharField(max_length=200, verbose_name="Nazwa buildu")
    creator_name = models.CharField(max_length=60, default="Społeczność", verbose_name="Twórca")
    winrate = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, verbose_name="WR% buildu")
    favorites = models.PositiveIntegerField(default=0, verbose_name="Ulubione w grze")
    items = models.ManyToManyField(Item, related_name='builds', blank=True)
    purchase_order = models.TextField(
        help_text="Kolejność zakupu za Dusze (Early Lane -> Mid Game -> Late Tier IV)"
    )
    creator_notes = models.TextField(blank=True, verbose_name="Sugestie twórcy i taktyka na linii")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-favorites', '-created_at']

    def rating_summary(self):
        return self.ratings.aggregate(avg=Avg('score'), count=Count('id'))

    def __str__(self):
        return f"{self.champion.name} - {self.title}"


class BuildRating(models.Model):
    """Ocena buildu w skali 1-5 gwiazdek (jedna ocena na użytkownika)."""
    build = models.ForeignKey(Build, on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='build_ratings')
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['build', 'user'], name='unique_build_rating_per_user'),
            models.CheckConstraint(condition=models.Q(score__gte=1, score__lte=5), name='build_rating_score_1_5'),
        ]

    def __str__(self):
        return f"{self.user.username}: {self.score}★ ({self.build})"


class Summoner(models.Model):
    """Profil gracza z rankingu Deadlocka (leaderboard + historia meczów z API)."""
    account_id = models.PositiveBigIntegerField(unique=True, null=True, blank=True, verbose_name="SteamID3")
    name = models.CharField(max_length=60, verbose_name="Nazwa gracza")
    tagline = models.CharField(max_length=10, default="EU")
    tier = models.CharField(max_length=40, default="Nieznana")
    rank_image_url = models.URLField(max_length=400, blank=True)
    leaderboard_rank = models.PositiveIntegerField(null=True, blank=True, verbose_name="Miejsce w rankingu")
    wins = models.PositiveIntegerField(default=0)
    losses = models.PositiveIntegerField(default=0)
    main_champion = models.ForeignKey(Champion, on_delete=models.SET_NULL, null=True, blank=True)
    recent_matches_summary = models.TextField(blank=True)
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['leaderboard_rank', 'name']

    @property
    def winrate(self):
        total = self.wins + self.losses
        return round((self.wins / total) * 100, 1) if total > 0 else 0.0

    def __str__(self):
        return f"{self.name}#{self.tagline}"


class Comment(models.Model):
    """Komentarze pod buildami bohaterów oraz na profilach graczy (CRUD)."""
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    build = models.ForeignKey(Build, on_delete=models.CASCADE, related_name='comments', null=True, blank=True)
    summoner = models.ForeignKey(Summoner, on_delete=models.CASCADE, related_name='comments', null=True, blank=True)
    content = models.TextField(verbose_name="Treść opinii")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reactions = GenericRelation(Reaction)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Komentarz {self.author.username} ({self.created_at:%Y-%m-%d %H:%M})"


class ForumPost(models.Model):
    """Wątki na forum dyskusyjnym poświęconym bohaterom i taktykom Deadlock (CRUD)."""
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='forum_posts')
    champion = models.ForeignKey(Champion, on_delete=models.SET_NULL, null=True, blank=True, related_name='forum_posts')
    title = models.CharField(max_length=140, verbose_name="Tytuł wątku")
    content = models.TextField(verbose_name="Treść wpisu")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reactions = GenericRelation(Reaction)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} ({self.author.username})"


class ForumReply(models.Model):
    """Odpowiedź w wątku na forum."""
    post = models.ForeignKey(ForumPost, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='forum_replies')
    content = models.TextField(verbose_name="Treść odpowiedzi")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reactions = GenericRelation(Reaction)

    class Meta:
        ordering = ['created_at']
        verbose_name_plural = "Forum replies"

    def __str__(self):
        return f"Odpowiedź {self.author.username} w '{self.post.title}'"


class LoginAttempt(models.Model):
    """Dziennik prób logowania – podstawa limitu nieudanych prób (ochrona przed brute force)."""
    username = models.CharField(max_length=150, db_index=True, verbose_name="Login (wpisany)")
    ip_address = models.GenericIPAddressField(null=True, blank=True, db_index=True, verbose_name="Adres IP")
    successful = models.BooleanField(default=False, verbose_name="Udana")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Próba logowania"
        verbose_name_plural = "Próby logowania"

    def __str__(self):
        status = "OK" if self.successful else "BŁĄD"
        return f"{status} {self.username} z {self.ip_address} ({self.created_at:%Y-%m-%d %H:%M})"
