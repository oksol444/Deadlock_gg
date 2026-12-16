"""Limit nieudanych prób logowania na login i adres IP (settings.LOGIN_*).

Blokada działa też dla nieistniejących loginów, więc nie zdradza, czy konto istnieje.
"""
import hmac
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
    """IP klienta. Za ALB ostatni wpis X-Forwarded-For (wcześniejsze może podrobić klient)."""
    if not request:
        return None
    trusted = _setting('LOGIN_TRUSTED_PROXIES', 0)
    secret = _setting('CDN_ORIGIN_SECRET', '')
    sent = request.META.get('HTTP_X_ORIGIN_VERIFY', '')
    # bajty, bo compare_digest nie przyjmuje tekstu spoza ASCII
    if trusted > 0 and secret and hmac.compare_digest(sent.encode(), secret.encode()):
        trusted += 1  # żądanie przez CloudFront: o jeden zaufany serwer pośredniczący więcej
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if trusted > 0 and forwarded:
        hops = [h.strip() for h in forwarded.split(',') if h.strip()]
        if len(hops) >= trusted:
            return hops[-trusted]
    return request.META.get('REMOTE_ADDR')


def _normalize(username):
    # PostgreSQL nie przyjmuje znaku NUL
    return (username or '').replace('\x00', '').strip().lower()[:150]


def _recent_failures(**filters):
    since = timezone.now() - lockout()
    return LoginAttempt.objects.filter(successful=False, created_at__gte=since, **filters)


def lock_status(username, ip):
    """Zwraca (zablokowane, minut do odblokowania, pozostałe próby)."""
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
    # usuwa wpisy starsze niż 30 dni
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
    """Sprawdza blokadę przed weryfikacją hasła."""

    lockout_message = ("Zbyt wiele nieudanych prób logowania. Spróbuj ponownie za %(minutes)d min.")
    remaining_message = "Nieprawidłowy login lub hasło. Pozostałe próby: %(remaining)d."

    def clean(self):
        username = self.data.get('username', '')
        ip = client_ip(self.request)

        locked, minutes, _ = lock_status(username, ip)
        if locked:
            # przy blokadzie hasło nie jest sprawdzane
            from .session_monitor import record_event
            from .models import AuthEvent
            record_event(AuthEvent.LOCKED, username, self.request)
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

        # puste pole - hasło nie było sprawdzane
        if self.get_user() is not None:
            record_attempt(username, ip, successful=True)
        return cleaned


class RateLimitedAuthenticationForm(RateLimitedLoginMixin, AuthenticationForm):
    pass


class RateLimitedAdminAuthenticationForm(RateLimitedLoginMixin, AdminAuthenticationForm):
    pass
