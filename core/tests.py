from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import sync
from .models import (Build, BuildRating, Champion, Comment, ForumPost, ForumReply, Item,
                     LoginAttempt, Reaction, Summoner)


class FakeAPI:
    """Podróbka DeadlockAPI zwracająca dane w formacie api.deadlock-api.com."""

    def heroes(self):
        return [
            {'id': 1, 'name': 'Infernus', 'hero_type': 'mystic', 'player_selectable': True,
             'disabled': False, 'in_development': False, 'tags': ['Arsonist'], 'complexity': 1,
             'description': {'role': 'Lights up enemies', 'playstyle': 'Burn', 'lore': 'Bar'},
             'images': {'icon_image_small_webp': 'https://img/inferno.webp'}},
            {'id': 2, 'name': 'Seven', 'hero_type': 'mystic', 'player_selectable': True,
             'disabled': False, 'in_development': False, 'description': {}, 'images': {}},
            {'id': 99, 'name': 'Hidden', 'hero_type': 'brawler', 'player_selectable': True,
             'disabled': False, 'in_development': True},
        ]

    def hero_stats(self):
        return [
            {'hero_id': 1, 'wins': 60, 'matches': 100, 'total_kills': 700, 'total_deaths': 500, 'total_assists': 900},
            {'hero_id': 2, 'wins': 40, 'matches': 20, 'total_kills': 0, 'total_deaths': 0, 'total_assists': 0},
        ]

    def hero_ban_stats(self):
        return [{'hero_id': 1, 'bans': 5, 'matches': 50}]

    def upgrade_items(self):
        return [
            {'id': 10, 'name': 'Extended Magazine', 'item_slot_type': 'weapon', 'item_tier': 1,
             'cost': 800, 'shopable': True, 'shop_image_webp': 'https://img/mag.webp'},
            {'id': 11, 'name': 'Extra Health', 'item_slot_type': 'vitality', 'item_tier': 1,
             'cost': 800, 'shopable': True},
            {'id': 12, 'name': 'Not In Shop', 'item_slot_type': 'spirit', 'shopable': False},
        ]

    def hero_builds(self, hero_id, limit=3):
        return [{
            'num_favorites': 1234,
            'hero_build': {
                'hero_build_id': 500 + hero_id, 'hero_id': hero_id, 'author_account_id': 42,
                'name': f'Build {hero_id}', 'description': 'Opis',
                'details': {'mod_categories': [
                    {'name': 'Early Game', 'mods': [{'ability_id': 10}, {'ability_id': 11}]},
                    {'name': '', 'mods': [{'ability_id': 999}]},
                ]},
            },
        }]

    def ranks(self):
        return [{'tier': 11, 'name': 'Eternus', 'images': {'large_subrank5_webp': 'https://img/r.webp'}}]

    def leaderboard(self, region='Europe'):
        return {'entries': [
            {'account_name': 'ProPlayer', 'possible_account_ids': [777], 'rank': 1, 'top_hero_ids': [1]},
            {'account_name': 'NoId', 'possible_account_ids': [], 'rank': 2},
        ]}

    def player_rank(self, account_id):
        return {'badge': 115}

    def player_match_history(self, account_id):
        return [
            {'hero_id': 1, 'player_team': 0, 'match_result': 0, 'player_kills': 10, 'player_deaths': 2,
             'player_assists': 5, 'net_worth': 40000, 'match_duration_s': 1800},
            {'hero_id': 1, 'player_team': 1, 'match_result': 0, 'player_kills': 1, 'player_deaths': 8,
             'player_assists': 2, 'net_worth': 20000, 'match_duration_s': 1500},
            {'hero_id': 2, 'player_team': 1, 'match_result': 1},
        ]


def quiet(*_):
    pass


class SyncTests(TestCase):
    def test_full_sync(self):
        api = FakeAPI()
        # lokalny bohater o tej samej nazwie zostaje zaktualizowany, a nie zduplikowany
        Champion.objects.create(name='Infernus', title='stary', role='OTHER', winrate=1)
        Champion.objects.create(name='Fathom', title='fikcyjny', role='OTHER', winrate=1)

        sync.sync_heroes(api, log=quiet)
        sync.sync_items(api, log=quiet)
        sync.prune_local_data(log=quiet)
        sync.sync_builds(api, log=quiet)
        sync.sync_players(api, log=quiet)

        self.assertEqual(Champion.objects.count(), 2)  # Hidden (in_development) i Fathom (lokalny) pominięte
        inf = Champion.objects.get(hero_id=1)
        self.assertEqual(inf.title, 'Lights up enemies')
        self.assertEqual(inf.role, 'MYSTIC')
        self.assertEqual(inf.winrate, Decimal('60.0'))
        self.assertEqual(inf.banrate, Decimal('10.0'))
        self.assertEqual(inf.pickrate, Decimal('100.0'))  # dane testowe są nierealne -> obcięte do 100%
        self.assertEqual(inf.avg_kills, Decimal('7.0'))
        self.assertEqual(inf.icon_url, 'https://img/inferno.webp')

        self.assertEqual(Item.objects.count(), 2)
        build = Build.objects.get(api_build_id=501)
        self.assertEqual(build.favorites, 1234)
        self.assertEqual(list(build.items.values_list('name', flat=True).order_by('name')),
                         ['Extended Magazine', 'Extra Health'])
        self.assertIn('Early Game: Extended Magazine, Extra Health', build.purchase_order)

        player = Summoner.objects.get(account_id=777)
        self.assertEqual(player.tier, 'Eternus 5')
        self.assertEqual((player.wins, player.losses), (2, 1))
        self.assertEqual(player.main_champion, inf)
        self.assertEqual(Summoner.objects.count(), 1)

        # ponowna synchronizacja nie duplikuje danych
        sync.sync_builds(api, log=quiet)
        sync.sync_players(api, log=quiet)
        self.assertEqual(Build.objects.count(), 2)
        self.assertEqual(Summoner.objects.count(), 1)


class BaseDataMixin:
    def setUp(self):
        self.user = User.objects.create_user('ala', password='Haslo1234!')
        self.other = User.objects.create_user('ola', password='Haslo1234!')
        self.champ = Champion.objects.create(name='Haze', title='t', role='ASSASSIN', winrate=50)
        self.build = Build.objects.create(champion=self.champ, title='B', purchase_order='x')
        self.post = ForumPost.objects.create(author=self.user, title='Wątek', content='Treść')


class ForumReplyTests(BaseDataMixin, TestCase):
    def test_anonymous_cannot_reply(self):
        r = self.client.post(reverse('forum_detail', args=[self.post.pk]), {'content': 'hej'})
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('login'), r['Location'])
        self.assertEqual(ForumReply.objects.count(), 0)

    def test_reply_and_redirect_to_last_page(self):
        for i in range(10):
            ForumReply.objects.create(post=self.post, author=self.user, content=f'r{i}')
        self.client.force_login(self.other)
        r = self.client.post(reverse('forum_detail', args=[self.post.pk]), {'content': 'nowa'})
        reply = ForumReply.objects.get(content='nowa')
        self.assertTrue(r['Location'].endswith(f'?page=2#reply-{reply.pk}'))
        page2 = self.client.get(reverse('forum_detail', args=[self.post.pk]) + '?page=2')
        self.assertContains(page2, 'nowa')
        self.assertNotContains(page2, '>r0<')

    def test_only_author_or_staff_can_edit_and_delete_reply(self):
        reply = ForumReply.objects.create(post=self.post, author=self.user, content='moja')
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('edit_forum_reply', args=[reply.pk]), {'content': 'x'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('delete_forum_reply', args=[reply.pk])).status_code, 403)
        self.client.force_login(self.user)
        self.client.post(reverse('edit_forum_reply', args=[reply.pk]), {'content': 'zmieniona'})
        reply.refresh_from_db()
        self.assertEqual(reply.content, 'zmieniona')
        self.client.post(reverse('delete_forum_reply', args=[reply.pk]))
        self.assertFalse(ForumReply.objects.exists())

    def test_forum_list_shows_reply_count(self):
        ForumReply.objects.create(post=self.post, author=self.user, content='a')
        ForumReply.objects.create(post=self.post, author=self.user, content='b')
        r = self.client.get(reverse('forum_list'))
        self.assertEqual(r.context['posts'][0].reply_count, 2)


class PaginationTests(BaseDataMixin, TestCase):
    def test_forum_pagination(self):
        for i in range(25):
            ForumPost.objects.create(author=self.user, title=f'T{i}', content='c')
        r = self.client.get(reverse('forum_list'))
        self.assertEqual(len(r.context['posts']), 10)
        self.assertEqual(r.context['page_obj'].paginator.num_pages, 3)
        r = self.client.get(reverse('forum_list') + '?page=999')  # poza zakresem -> ostatnia
        self.assertEqual(r.context['page_obj'].number, 3)
        r = self.client.get(reverse('forum_list') + '?page=abc')  # śmieci -> pierwsza
        self.assertEqual(r.context['page_obj'].number, 1)

    def test_index_pagination_keeps_filters(self):
        for i in range(20):
            Champion.objects.create(name=f'Mystic{i}', title='t', role='MYSTIC', winrate=50)
        r = self.client.get(reverse('index') + '?role=MYSTIC')
        self.assertEqual(r.context['total_champions'], 20)
        self.assertContains(r, 'href="?role=MYSTIC&amp;page=2"')

    def test_build_comments_pagination(self):
        for i in range(15):
            Comment.objects.create(author=self.user, build=self.build, content=f'k{i}')
        r = self.client.get(reverse('build_detail', args=[self.build.pk]) + '?page=2')
        self.assertEqual(len(r.context['comments']), 5)


class RatingTests(BaseDataMixin, TestCase):
    def test_rate_update_and_remove(self):
        self.client.force_login(self.user)
        url = reverse('rate_build', args=[self.build.pk])
        self.client.post(url, {'score': 4})
        self.client.post(url, {'score': 2})
        self.assertEqual(BuildRating.objects.get().score, 2)
        self.client.force_login(self.other)
        self.client.post(url, {'score': 5})
        r = self.client.get(reverse('build_detail', args=[self.build.pk]))
        self.assertEqual(r.context['build'].avg_rating, 3.5)
        self.assertEqual(r.context['build'].rating_count, 2)
        self.client.post(url, {'score': 0})
        self.assertEqual(BuildRating.objects.count(), 1)

    def test_invalid_score_rejected(self):
        self.client.force_login(self.user)
        for bad in (6, -1, 'abc'):
            self.client.post(reverse('rate_build', args=[self.build.pk]), {'score': bad})
        self.assertFalse(BuildRating.objects.exists())

    def test_rating_requires_login_and_post(self):
        url = reverse('rate_build', args=[self.build.pk])
        self.assertEqual(self.client.post(url, {'score': 3}).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_open_redirect_blocked(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse('rate_build', args=[self.build.pk]),
                             {'score': 3, 'next': 'https://evil.example.com/'})
        self.assertEqual(r['Location'], reverse('build_detail', args=[self.build.pk]))


class ReactionTests(BaseDataMixin, TestCase):
    def test_toggle_reaction(self):
        self.client.force_login(self.other)
        url = reverse('toggle_reaction', args=['post', self.post.pk, 'like'])
        self.client.post(url)
        self.assertEqual(Reaction.objects.count(), 1)
        self.client.post(reverse('toggle_reaction', args=['post', self.post.pk, 'love']))
        self.assertEqual(Reaction.objects.count(), 2)
        self.client.post(url)  # drugi klik cofa reakcję
        self.assertEqual(list(Reaction.objects.values_list('kind', flat=True)), ['love'])

    def test_reaction_counts_in_context(self):
        reply = ForumReply.objects.create(post=self.post, author=self.user, content='x')
        ct = ContentType.objects.get_for_model(ForumReply)
        Reaction.objects.create(user=self.user, content_type=ct, object_id=reply.pk, kind='funny')
        Reaction.objects.create(user=self.other, content_type=ct, object_id=reply.pk, kind='funny')
        self.client.force_login(self.user)
        r = self.client.get(reverse('forum_detail', args=[self.post.pk]))
        funny = next(x for x in r.context['replies'][0].reaction_list if x['kind'] == 'funny')
        self.assertEqual(funny['count'], 2)
        self.assertTrue(funny['mine'])

    def test_comment_reaction_and_invalid_kind(self):
        comment = Comment.objects.create(author=self.user, build=self.build, content='c')
        self.client.force_login(self.other)
        r = self.client.post(reverse('toggle_reaction', args=['comment', comment.pk, 'wow']))
        self.assertEqual(r['Location'], reverse('build_detail', args=[self.build.pk]))
        self.assertEqual(self.client.post(reverse('toggle_reaction', args=['comment', comment.pk, 'xxx'])).status_code, 404)
        self.assertEqual(self.client.post(reverse('toggle_reaction', args=['user', 1, 'like'])).status_code, 404)

    def test_anonymous_cannot_react(self):
        r = self.client.post(reverse('toggle_reaction', args=['post', self.post.pk, 'like']))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Reaction.objects.exists())


class PageRenderTests(BaseDataMixin, TestCase):
    def test_pages_render(self):
        summoner = Summoner.objects.create(name='P', account_id=1)
        Comment.objects.create(author=self.user, build=self.build, content='c')
        self.client.force_login(self.user)
        for url in (reverse('index'), reverse('champion_detail', args=[self.champ.pk]),
                    reverse('build_detail', args=[self.build.pk]), reverse('summoner_detail', args=[summoner.pk]),
                    reverse('forum_list'), reverse('forum_detail', args=[self.post.pk])):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class LoginRateLimitTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ala', password='Dobre1234!')
        self.url = reverse('login')

    def attempt(self, password, username='ala', ip='10.0.0.1'):
        return self.client.post(self.url, {'username': username, 'password': password}, REMOTE_ADDR=ip)

    def test_lockout_after_five_failures_blocks_even_correct_password(self):
        for _ in range(4):
            self.attempt('zle')
        r = self.attempt('zle')
        self.assertContains(r, 'Zbyt wiele nieudanych prób')
        r = self.attempt('Dobre1234!')  # poprawne hasło też nie przechodzi w trakcie blokady
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Zbyt wiele nieudanych prób')
        self.assertNotIn('_auth_user_id', self.client.session)
        # próby w trakcie blokady nie są zapisywane (nie wydłużają blokady)
        self.assertEqual(LoginAttempt.objects.filter(successful=False).count(), 5)

    def test_remaining_attempts_warning(self):
        self.attempt('zle')
        r = self.attempt('zle')
        self.assertContains(r, 'Pozostałe próby: 3')

    def test_lock_expires_after_window(self):
        for _ in range(5):
            self.attempt('zle')
        LoginAttempt.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        r = self.attempt('Dobre1234!')
        self.assertEqual(r.status_code, 302)
        self.assertIn('_auth_user_id', self.client.session)

    def test_success_resets_counter(self):
        for _ in range(4):
            self.attempt('zle')
        self.assertEqual(self.attempt('Dobre1234!').status_code, 302)
        self.client.logout()
        self.assertFalse(LoginAttempt.objects.filter(successful=False).exists())
        r = self.attempt('zle')  # licznik liczy od nowa -> zwykły błąd, bez ostrzeżenia o próbach
        self.assertContains(r, 'errorlist')
        self.assertNotContains(r, 'Pozostałe próby')
        self.assertEqual(LoginAttempt.objects.filter(successful=False).count(), 1)

    def test_lock_is_case_insensitive_and_works_for_unknown_users(self):
        for name in ('ALA', 'Ala', 'ala', ' ala ', 'aLa'):
            self.attempt('zle', username=name)
        self.assertContains(self.attempt('Dobre1234!'), 'Zbyt wiele')
        for _ in range(5):
            self.attempt('x', username='nie_istnieje')
        self.assertContains(self.attempt('x', username='nie_istnieje'), 'Zbyt wiele')

    def test_ip_limit_across_many_usernames(self):
        for i in range(20):
            self.attempt('zle', username=f'konto{i}', ip='10.9.9.9')
        # z tego IP zablokowane nawet poprawne dane innego konta
        self.assertContains(self.attempt('Dobre1234!', ip='10.9.9.9'), 'Zbyt wiele')
        # z innego IP logowanie działa
        self.assertEqual(self.attempt('Dobre1234!', ip='10.1.1.1').status_code, 302)

    def test_empty_password_not_recorded(self):
        self.attempt('')
        self.assertFalse(LoginAttempt.objects.exists())

    def test_admin_login_is_limited(self):
        User.objects.create_superuser('boss', password='Admin1234!')
        url = reverse('admin:login')
        for _ in range(5):
            self.client.post(url, {'username': 'boss', 'password': 'zle'}, REMOTE_ADDR='10.0.0.2')
        r = self.client.post(url, {'username': 'boss', 'password': 'Admin1234!'}, REMOTE_ADDR='10.0.0.2')
        self.assertContains(r, 'Zbyt wiele nieudanych prób')

    def test_admin_unlock_action(self):
        for _ in range(5):
            self.attempt('zle')
        User.objects.create_superuser('boss', password='Admin1234!')
        self.client.force_login(User.objects.get(username='boss'))
        self.client.post(reverse('admin:core_loginattempt_changelist'), {
            'action': 'unlock_selected',
            '_selected_action': list(LoginAttempt.objects.values_list('pk', flat=True)),
        })
        self.client.logout()
        self.assertEqual(self.attempt('Dobre1234!').status_code, 302)


class DeploymentReadinessTests(TestCase):
    """Elementy potrzebne do działania za load balancerem i w wielu instancjach."""

    def test_health_check_ignores_allowed_hosts(self):
        # ALB odpytuje instancję po prywatnym IP, którego nie ma w ALLOWED_HOSTS
        r = self.client.get('/health/', HTTP_HOST='10.0.1.23:8000')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'ok')

    def test_health_check_reports_database_failure(self):
        from unittest import mock
        with mock.patch('core.middleware.connection.cursor', side_effect=Exception('db down')):
            r = self.client.get('/health/')
        self.assertEqual(r.status_code, 503)

    def test_client_ip_behind_load_balancer(self):
        from django.test import RequestFactory, override_settings
        from .login_limit import client_ip
        rf = RequestFactory()
        # klient podrabia nagłówek; ALB dopisuje prawdziwy adres na końcu
        request = rf.get('/', HTTP_X_FORWARDED_FOR='6.6.6.6, 83.1.2.3', REMOTE_ADDR='10.0.0.5')
        with override_settings(LOGIN_TRUSTED_PROXIES=1):
            self.assertEqual(client_ip(request), '83.1.2.3')
        with override_settings(LOGIN_TRUSTED_PROXIES=0):  # lokalnie bez proxy: nagłówek ignorowany
            self.assertEqual(client_ip(request), '10.0.0.5')

    def test_login_limit_per_real_client_behind_alb(self):
        from django.test import override_settings
        User.objects.create_user('ala', password='Dobre1234!')
        with override_settings(LOGIN_TRUSTED_PROXIES=1):
            for i in range(20):  # atakujący z jednego IP sprawdza 20 kont
                self.client.post(reverse('login'), {'username': f'u{i}', 'password': 'x'},
                                 REMOTE_ADDR='10.0.0.5', HTTP_X_FORWARDED_FOR='6.6.6.6')
            # inny użytkownik za tym samym ALB loguje się normalnie
            r = self.client.post(reverse('login'), {'username': 'ala', 'password': 'Dobre1234!'},
                                 REMOTE_ADDR='10.0.0.5', HTTP_X_FORWARDED_FOR='83.1.2.3')
        self.assertEqual(r.status_code, 302)

    def test_uploaded_image_is_shrunk_before_saving(self):
        import shutil
        import tempfile
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image
        from .models import UserProfile

        buffer = BytesIO()
        Image.new('RGB', (600, 300), 'red').save(buffer, format='PNG')
        media = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=media):
                user = User.objects.create_user('img', password='x')
                profile = UserProfile.objects.create(
                    user=user, avatar=SimpleUploadedFile('a.png', buffer.getvalue(), content_type='image/png'))
                profile.avatar.open()
                self.assertEqual(Image.open(profile.avatar).size, (128, 64))
                profile.avatar.close()
                profile.save()  # ponowny zapis bez nowego pliku nie przetwarza obrazu
        finally:
            shutil.rmtree(media, ignore_errors=True)

    def test_migrate_safe_and_sync_skip_when_fresh(self):
        from io import StringIO
        from django.core.management import call_command
        call_command('migrate_safe', verbosity=0)
        Champion.objects.create(name='X', title='t', role='OTHER', winrate=50, hero_id=1,
                                synced_at=timezone.now())
        out = StringIO()
        call_command('sync_deadlock', max_age_hours=12, stdout=out)  # nie łączy się z API
        self.assertIn('pomijam', out.getvalue())


# Wymagania haseł, zdjęcia na forum

import os
import shutil
import tempfile
from io import BytesIO

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from .models import UserProfile

STRONG = 'Mocne#Haslo42'


def register(client, username='nowy', email='nowy@example.com', password=STRONG):
    return client.post(reverse('register'), {
        'username': username, 'email': email, 'password1': password, 'password2': password,
    })


class PasswordRequirementTests(TestCase):
    def assert_rejected(self, password, fragment):
        r = register(self.client, password=password)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, fragment)
        self.assertFalse(User.objects.filter(username='nowy').exists())

    def test_weak_passwords_rejected(self):
        self.assert_rejected('Kr#tkie1', 'co najmniej 10')
        self.assert_rejected('mocne#haslo42', 'wielką literę')
        self.assert_rejected('MOCNE#HASLO42', 'małą literę')
        self.assert_rejected('Mocne#Haslo', 'cyfrę')
        self.assert_rejected('MocneHaslo42', 'znak specjalny')

    def test_strong_password_creates_active_account_without_email(self):
        page = self.client.get(reverse('register'))
        self.assertContains(page, 'co najmniej 10 znaków')
        r = register(self.client)
        self.assertRedirects(r, reverse('index'))
        user = User.objects.get(username='nowy')
        self.assertTrue(user.is_active)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)  # od razu zalogowany
        self.assertTrue(UserProfile.objects.filter(user=user).exists())
        self.assertEqual(len(mail.outbox), 0)  # żaden e-mail nie jest wysyłany

    def test_duplicate_email_rejected(self):
        User.objects.create_user('ktos', email='Nowy@Example.com', password=STRONG)
        r = register(self.client)
        self.assertContains(r, 'Konto z tym adresem e-mail już istnieje.')


def png_bytes(size=(2400, 1200)):
    buffer = BytesIO()
    Image.new('RGB', size, 'blue').save(buffer, format='PNG')
    return buffer.getvalue()


class ForumImageTests(BaseDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()
        self.client.force_login(self.user)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def upload(self, data=None, name='zdjecie.png'):
        return SimpleUploadedFile(name, data or png_bytes(), content_type='image/png')

    def test_post_with_image_is_resized_and_renamed(self):
        r = self.client.post(reverse('forum_list'), {
            'title': 'Ze zdjęciem', 'content': 'Treść', 'image': self.upload()})
        post = ForumPost.objects.get(title='Ze zdjęciem')
        self.assertRedirects(r, reverse('forum_detail', args=[post.pk]))
        self.assertTrue(post.image.name.startswith('forum/'))
        self.assertNotIn('zdjecie', post.image.name)
        with Image.open(post.image.path) as img:
            self.assertEqual(img.size, (1600, 800))
        self.assertContains(self.client.get(reverse('forum_detail', args=[post.pk])), post.image.url)

    def test_reply_with_image(self):
        self.client.post(reverse('forum_detail', args=[self.post.pk]),
                         {'content': 'Odpowiedź', 'image': self.upload(png_bytes((300, 200)))})
        self.assertTrue(ForumReply.objects.get(content='Odpowiedź').image)

    def test_non_image_rejected(self):
        r = self.client.post(reverse('forum_list'), {
            'title': 'Zły plik', 'content': 'x',
            'image': SimpleUploadedFile('wirus.png', b'to nie jest obraz', content_type='image/png')})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(ForumPost.objects.filter(title='Zły plik').exists())

    @override_settings(FORUM_IMAGE_MAX_MEGAPIXELS=1)
    def test_too_many_pixels_rejected(self):
        r = self.client.post(reverse('forum_list'), {
            'title': 'Ogromne', 'content': 'x', 'image': self.upload(png_bytes((2000, 1000)))})
        self.assertContains(r, 'za dużą rozdzielczość')

    def test_image_file_removed_on_replace_and_delete(self):
        post = ForumPost.objects.create(author=self.user, title='T', content='c', image=self.upload())
        first = post.image.path
        post.image = self.upload(png_bytes((100, 100)))
        post.save()
        self.assertFalse(os.path.exists(first))
        second = post.image.path
        post.delete()
        self.assertFalse(os.path.exists(second))


class SecurityHeadersTests(TestCase):
    def test_headers_present_on_pages(self):
        for url in (reverse('index'), reverse('forum_list'), reverse('register'), reverse('login')):
            r = self.client.get(url)
            csp = r.headers.get('Content-Security-Policy', '')
            self.assertIn("script-src 'self'", csp, url)
            self.assertIn("frame-ancestors 'none'", csp, url)
            self.assertNotIn("script-src 'self' 'unsafe-inline'", csp, url)
            self.assertIn('camera=()', r.headers.get('Permissions-Policy', ''), url)
            self.assertEqual(r.headers.get('Cross-Origin-Resource-Policy'), 'same-origin', url)
            self.assertEqual(r.headers.get('Cross-Origin-Opener-Policy'), 'same-origin', url)
            self.assertEqual(r.headers.get('X-Frame-Options'), 'DENY', url)

    def test_no_inline_scripts_in_pages(self):
        # CSP blokuje skrypty inline - strony nie mogą od nich zależeć
        import re
        user = User.objects.create_user('ala', password='Mocne#Haslo42')
        for url, login in ((reverse('register'), False), (reverse('index'), False), (reverse('forum_list'), True)):
            if login:
                self.client.force_login(user)
            html = self.client.get(url).content.decode()
            self.assertIsNone(re.search(r'<script(?![^>]*\bsrc=)[^>]*>', html), url)
            self.assertIsNone(re.search(r'\son[a-z]+="', html), url)

    def test_register_script_served_as_file(self):
        html = self.client.get(reverse('register')).content.decode()
        self.assertIn('js/register.js', html)


from django.test import override_settings  # noqa: E402

from .models import AuthEvent, UserSession  # noqa: E402


class SessionMonitoringTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('ala', password='Dobre1234!')

    def login(self, client, password='Dobre1234!', agent='Test'):
        return client.post(reverse('login'), {'username': 'ala', 'password': password}, HTTP_USER_AGENT=agent)

    def test_login_failed_and_logout_are_logged(self):
        self.login(self.client, password='zle')
        self.login(self.client)
        self.client.post(reverse('logout'))
        kinds = list(AuthEvent.objects.filter(username__iexact='ala').order_by('created_at').values_list('kind', flat=True))
        self.assertEqual(kinds, [AuthEvent.FAILED, AuthEvent.LOGIN, AuthEvent.LOGOUT])
        self.assertIsNotNone(UserSession.objects.get(user=self.user).ended_at)

    def test_page_lists_sessions_and_history(self):
        self.login(self.client, agent='Przegladarka-A')
        r = self.client.get(reverse('account_security'))
        self.assertContains(r, 'to urządzenie')
        self.assertContains(r, 'Przegladarka-A')
        self.assertContains(r, 'Zalogowanie')

    def test_end_other_sessions(self):
        other = self.client_class()
        self.login(other, agent='Telefon')
        self.login(self.client, agent='Laptop')
        self.assertEqual(self.client.get(reverse('account_security')).context['sessions'].count(), 2)
        self.client.post(reverse('account_security'))
        self.assertEqual(other.get(reverse('account_security')).status_code, 302)  # wylogowany
        self.assertEqual(self.client.get(reverse('account_security')).status_code, 200)
        self.assertTrue(AuthEvent.objects.filter(kind=AuthEvent.REVOKED).exists())

    def test_page_requires_login(self):
        self.assertEqual(self.client.get(reverse('account_security')).status_code, 302)

    def test_locked_attempt_is_logged(self):
        for _ in range(6):
            self.login(self.client, password='zle')
        self.assertTrue(AuthEvent.objects.filter(kind=AuthEvent.LOCKED, username='ala').exists())

    @override_settings(LOGIN_TRUSTED_PROXIES=1, CDN_ORIGIN_SECRET='tajne')
    def test_client_ip_behind_cloudfront(self):
        from .login_limit import client_ip
        from django.test import RequestFactory
        rf = RequestFactory()
        via_cdn = rf.get('/', HTTP_X_FORWARDED_FOR='1.1.1.1, 9.9.9.9, 52.0.0.1', HTTP_X_ORIGIN_VERIFY='tajne')
        self.assertEqual(client_ip(via_cdn), '9.9.9.9')
        forged = rf.get('/', HTTP_X_FORWARDED_FOR='9.9.9.9, 203.0.113.5', HTTP_X_ORIGIN_VERIFY='zle')
        self.assertEqual(client_ip(forged), '203.0.113.5')


class HostileInputTests(BaseDataMixin, TestCase):
    """Błędy znalezione w testach z agentem AI: nietypowe dane dawały 500 zamiast obsługi."""

    def test_unicode_digit_in_champion_filter(self):
        self.assertEqual(self.client.get(reverse('forum_list'), {'champion': '²'}).status_code, 200)

    def test_null_byte_in_query_is_rejected(self):
        for url in (reverse('index'), reverse('forum_list')):
            self.assertEqual(self.client.get(url + '?q=a%00b').status_code, 400)

    def test_null_byte_in_login(self):
        r = self.client.post(reverse('login'), {'username': 'a\x00b', 'password': 'x'})
        self.assertEqual(r.status_code, 200)
        # sprawdzenie w Pythonie: PostgreSQL odrzuca NUL także w zapytaniu
        self.assertNotIn('\x00', ''.join(AuthEvent.objects.values_list('username', flat=True)))

    @override_settings(LOGIN_TRUSTED_PROXIES=1, CDN_ORIGIN_SECRET='tajne')
    def test_non_ascii_origin_header(self):
        r = self.client.post(reverse('login'), {'username': 'a', 'password': 'x'},
                             HTTP_X_ORIGIN_VERIFY='ż', HTTP_X_FORWARDED_FOR='203.0.113.5')
        self.assertEqual(r.status_code, 200)


class AccessControlTests(BaseDataMixin, TestCase):
    """Każda operacja na cudzych danych i wejście do panelu bez uprawnień musi być odrzucone."""

    def setUp(self):
        self.owner = User.objects.create_user('wlasciciel', password='Haslo1234!')
        self.other = User.objects.create_user('obcy', password='Haslo1234!')
        self.post = ForumPost.objects.create(author=self.owner, title='t', content='c')
        self.reply = ForumReply.objects.create(author=self.owner, post=self.post, content='c')
        self.urls = [reverse('edit_forum_post', args=[self.post.pk]), reverse('delete_forum_post', args=[self.post.pk]),
                     reverse('edit_forum_reply', args=[self.reply.pk]), reverse('delete_forum_reply', args=[self.reply.pk])]

    def test_foreign_content(self):
        self.client.force_login(self.other)
        for url in self.urls:
            self.assertEqual(self.client.post(url, {'title': 'x', 'content': 'x'}).status_code, 403, url)
        self.assertTrue(ForumPost.objects.filter(pk=self.post.pk, title='t').exists())

    def test_anonymous(self):
        for url in self.urls:
            self.assertRedirects(self.client.post(url), f"{reverse('login')}?next={url}", fetch_redirect_response=False)

    def test_admin_panel_requires_staff(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get('/admin/').status_code, 302)

    def test_get_does_not_delete(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.urls[1]).status_code, 405)

    def test_open_redirect_blocked(self):
        self.client.force_login(self.owner)
        r = self.client.post(self.urls[3], {'next': 'https://zly.example/'})
        self.assertRedirects(r, reverse('forum_detail', args=[self.post.pk]), fetch_redirect_response=False)



class FooterTests(TestCase):
    def test_footer_on_pages(self):
        for url in (reverse('index'), reverse('forum_list'), reverse('login')):
            r = self.client.get(url)
            self.assertContains(r, 'class="site-footer"', msg_prefix=url)
            self.assertContains(r, 'deadlock-api.com', msg_prefix=url)
