"""Limit nieudanych prób logowania (ochrona przed zgadywaniem haseł / brute force).

Zasady (konfigurowalne w settings.py):
  * LOGIN_ATTEMPTS_LIMIT     – ile nieudanych prób na jeden login w oknie czasu (domyślnie 5),
  * LOGIN_IP_ATTEMPTS_LIMIT  – ile nieudanych prób z jednego adresu IP, niezależnie od loginu
                               (domyślnie 20 – chroni przed sprawdzaniem wielu kont naraz),
  * LOGIN_LOCKOUT_MINUTES    – długość okna i blokady w minutach (domyślnie 15).

Blokada działa też dla nieistniejących loginów i zwraca ten sam komunikat,
więc nie da się w ten sposób sprawdzić, czy dane konto istnieje.
"""
import math
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone

from .models import LoginAttempt


def _setting(name, default):
    return getattr(settings, name, default)


def user_limit():
    return _setting('LOGIN_ATTEMPTS_LIMIT', 5)


def ip_limit():
    return _setting('LOGIN_IP_ATTEMPTS_LIMIT', 20)


def lockout():
    return timedelta(minutes=_setting('LOGIN_LOCKOUT_MINUTES', 15))


def client_ip(request):
    """Adres IP klienta.

    Bez proxy (lokalnie): REMOTE_ADDR. Za load balancerem REMOTE_ADDR to adres ALB, więc
    wszyscy użytkownicy mieliby wspólny licznik prób. Wtedy (LOGIN_TRUSTED_PROXIES = 1)
    bierzemy adres, który ALB dopisał na KOŃCU nagłówka X-Forwarded-For. Wcześniejszych
    pozycji nie ufamy - może je podrobić sam klient, wysyłając własny nagłówek.
    """
    if not request:
        return None
    trusted = _setting('LOGIN_TRUSTED_PROXIES', 0)
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if trusted > 0 and forwarded:
        hops = [h.strip() for h in forwarded.split(',') if h.strip()]
        if len(hops) >= trusted:
            return hops[-trusted]
    return request.META.get('REMOTE_ADDR')


def _normalize(username):
    return (username or '').strip().lower()[:150]


def _recent_failures(**filters):
    since = timezone.now() - lockout()
    return LoginAttempt.objects.filter(successful=False, created_at__gte=since, **filters)


def lock_status(username, ip):
    """Zwraca (zablokowane: bool, minut do odblokowania: int, pozostałe próby dla loginu: int)."""
    username = _normalize(username)
    user_failures = _recent_failures(username=username)
    ip_failures = _recent_failures(ip_address=ip) if ip else LoginAttempt.objects.none()

    unlock_at = None
    for qs, limit in ((user_failures, user_limit()), (ip_failures, ip_limit())):
        if qs.count() >= limit:
            last = qs.order_by('-created_at').values_list('created_at', flat=True).first()
            candidate = last + lockout()
            unlock_at = max(unlock_at, candidate) if unlock_at else candidate

    remaining = max(user_limit() - user_failures.count(), 0)
    if unlock_at and unlock_at > timezone.now():
        minutes = math.ceil((unlock_at - timezone.now()).total_seconds() / 60)
        return True, max(minutes, 1), 0
    return False, 0, remaining


def record_attempt(username, ip, successful):
    username = _normalize(username)
    LoginAttempt.objects.create(username=username, ip_address=ip, successful=successful)
    if successful:
        # udane logowanie zeruje licznik dla tego loginu
        LoginAttempt.objects.filter(username=username, successful=False).delete()
    # sprzątanie: wpisy starsze niż 30 dni nie są już potrzebne
    LoginAttempt.objects.filter(created_at__lt=timezone.now() - timedelta(days=30)).delete()


def unlock(username=None, ip=None):
    """Ręczne odblokowanie (używane w panelu admina)."""
    qs = LoginAttempt.objects.filter(successful=False)
    if username:
        qs = qs.filter(username=_normalize(username))
    if ip:
        qs = qs.filter(ip_address=ip)
    return qs.delete()[0]


class RateLimitedLoginMixin:
    """Mixin do formularzy logowania Django – sprawdza blokadę przed weryfikacją hasła."""

    lockout_message = ("Zbyt wiele nieudanych prób logowania. Spróbuj ponownie za %(minutes)d min.")
    remaining_message = "Nieprawidłowy login lub hasło. Pozostałe próby: %(remaining)d."

    def clean(self):
        username = self.data.get('username', '')
        ip = client_ip(self.request)

        locked, minutes, _ = lock_status(username, ip)
        if locked:
            # hasło nie jest nawet sprawdzane – atakujący nie dostaje żadnej informacji zwrotnej
            raise forms.ValidationError(self.lockout_message, code='locked', params={'minutes': minutes})

        try:
            cleaned = super().clean()
        except forms.ValidationError as exc:
            record_attempt(username, ip, successful=False)
            locked, minutes, remaining = lock_status(username, ip)
            if locked:
                raise forms.ValidationError(self.lockout_message, code='locked', params={'minutes': minutes})
            if remaining <= 3 and getattr(exc, 'code', None) == 'invalid_login':
                raise forms.ValidationError(self.remaining_message, code='invalid_login',
                                            params={'remaining': remaining})
            raise

        # Puste pole loginu/hasła: Django nie sprawdza wtedy hasła (błąd pola) – nic nie zapisujemy.
        if self.get_user() is not None:
            record_attempt(username, ip, successful=True)
        return cleaned


class RateLimitedAuthenticationForm(RateLimitedLoginMixin, AuthenticationForm):
    inactive_message = ("Konto nie zostało jeszcze aktywowane. Kliknij link z e-maila "
                        "albo wyślij nowy link aktywacyjny.")

    def get_invalid_login_error(self):
        """Poprawne hasło do konta czekającego na potwierdzenie e-maila: konkretna podpowiedź.

        Komunikat pojawia się tylko po podaniu prawidłowego hasła, więc nie zdradza,
        czy dany login istnieje.
        """
        from django.contrib.auth.models import User
        from .accounts import awaiting_confirmation

        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')
        user = User.objects.select_related('profile').filter(username=username, is_active=False).first()
        if user and awaiting_confirmation(user) and user.check_password(password):
            return forms.ValidationError(self.inactive_message, code='inactive')
        return super().get_invalid_login_error()


class RateLimitedAdminAuthenticationForm(RateLimitedLoginMixin, AdminAuthenticationForm):
    pass
