"""Potwierdzanie adresu e-mail przy rejestracji.

Nowe konto powstaje jako nieaktywne (is_active=False, profile.email_confirmed=False).
Link z e-maila zawiera identyfikator użytkownika i jednorazowy token podpisany
SECRET_KEY - po kliknięciu konto zostaje aktywowane i token przestaje działać.
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode


class AccountActivationTokenGenerator(PasswordResetTokenGenerator):
    """Token ważny do pierwszego użycia: po potwierdzeniu e-maila zmienia się hash."""
    key_salt = 'core.accounts.AccountActivationTokenGenerator'

    def _make_hash_value(self, user, timestamp):
        confirmed = getattr(getattr(user, 'profile', None), 'email_confirmed', True)
        return f"{user.pk}{user.email}{confirmed}{timestamp}"


activation_token = AccountActivationTokenGenerator()


def activation_days():
    return max(settings.PASSWORD_RESET_TIMEOUT // 86400, 1)


def send_activation_email(request, user):
    """Wysyła link aktywacyjny. Adres strony bierze z żądania (za ALB: https + domena)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = request.build_absolute_uri(reverse('activate', args=[uid, activation_token.make_token(user)]))
    context = {'user': user, 'link': link, 'site': request.get_host(), 'days': activation_days()}
    subject = render_to_string('core/emails/activation_subject.txt', context).strip()
    body = render_to_string('core/emails/activation.txt', context)
    send_mail(subject, body, None, [user.email])  # nadawca: DEFAULT_FROM_EMAIL


def user_from_uid(uidb64):
    try:
        return User.objects.select_related('profile').get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None


def awaiting_confirmation(user):
    """Konto czeka na potwierdzenie e-maila (a nie np. zostało zablokowane przez admina)."""
    profile = getattr(user, 'profile', None)
    return profile is not None and not profile.email_confirmed
