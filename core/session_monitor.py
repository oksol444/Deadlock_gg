"""Monitoring sesji: dziennik logowań (AuthEvent) i aktywne sesje użytkownika (UserSession)."""
import logging
from datetime import timedelta

from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.contrib.sessions.models import Session
from django.dispatch import receiver
from django.utils import timezone

from .models import AuthEvent, UserSession

logger = logging.getLogger('deadlock.security')

EVENT_RETENTION = timedelta(days=90)
SEEN_INTERVAL = timedelta(seconds=60)


def _ip(request):
    from .login_limit import client_ip
    return client_ip(request)


def _agent(request):
    return (request.META.get('HTTP_USER_AGENT', '') if request else '')[:200]


def record_event(kind, username, request=None, user=None):
    username = (username or '').replace('\x00', '').strip()[:150]
    if user is None and username:
        user = User.objects.filter(username__iexact=username).first()
    ip = _ip(request)
    AuthEvent.objects.create(user=user, username=username, kind=kind, ip_address=ip, user_agent=_agent(request))
    log = logger.warning if kind in (AuthEvent.FAILED, AuthEvent.LOCKED) else logger.info
    log('auth_event=%s user=%s ip=%s', kind, username or '-', ip or '-')


def track_session(request, user):
    if not request.session.session_key:
        request.session.save()
    UserSession.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={'user': user, 'ip_address': _ip(request), 'user_agent': _agent(request),
                  'last_seen': timezone.now(), 'ended_at': None},
    )
    request.session['_tracked'] = True


def active_sessions(user):
    live = Session.objects.filter(expire_date__gt=timezone.now()).values('session_key')
    return UserSession.objects.filter(user=user, ended_at__isnull=True, session_key__in=live)


def end_other_sessions(request):
    current = request.session.session_key
    others = active_sessions(request.user).exclude(session_key=current)
    keys = list(others.values_list('session_key', flat=True))
    Session.objects.filter(session_key__in=keys).delete()
    UserSession.objects.filter(session_key__in=keys).update(ended_at=timezone.now())
    record_event(AuthEvent.REVOKED, request.user.username, request, request.user)
    return len(keys)


@receiver(user_logged_in)
def _on_login(sender, request, user, **kwargs):
    record_event(AuthEvent.LOGIN, user.username, request, user)
    track_session(request, user)
    AuthEvent.objects.filter(created_at__lt=timezone.now() - EVENT_RETENTION).delete()


@receiver(user_login_failed)
def _on_failed(sender, credentials, request=None, **kwargs):
    record_event(AuthEvent.FAILED, credentials.get('username'), request)


@receiver(user_logged_out)
def _on_logout(sender, request, user, **kwargs):
    if user is None:
        return
    record_event(AuthEvent.LOGOUT, user.username, request, user)
    key = request.session.session_key
    if key:
        UserSession.objects.filter(session_key=key).update(ended_at=timezone.now())


class SessionActivityMiddleware:
    """Aktualizuje ostatnią aktywność sesji (najwyżej raz na minutę)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and request.session.session_key:
            if not request.session.get('_tracked'):
                track_session(request, user)
            else:
                now = timezone.now()
                UserSession.objects.filter(session_key=request.session.session_key,
                                           last_seen__lt=now - SEEN_INTERVAL).update(last_seen=now)
        return self.get_response(request)
