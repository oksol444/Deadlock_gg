import string
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class DigitAndSpecialCharValidator:
    """Wymaga co najmniej jednej cyfry i jednego znaku specjalnego w haśle."""

    def __init__(self, min_digits=1, min_special=1):
        self.min_digits = min_digits
        self.min_special = min_special
        self.special_chars = set(string.punctuation)

    def validate(self, password, user=None):
        errors = []
        if sum(c.isdigit() for c in password) < self.min_digits:
            errors.append(ValidationError(
                _("Hasło musi zawierać co najmniej %(n)d cyfrę."),
                code="password_no_digit",
                params={"n": self.min_digits},
            ))
        if sum(c in self.special_chars for c in password) < self.min_special:
            errors.append(ValidationError(
                _("Hasło musi zawierać co najmniej %(n)d znak specjalny (np. !@#$%%)."),
                code="password_no_special",
                params={"n": self.min_special},
            ))
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return _("Hasło musi zawierać co cyfrę i znak specjalny.") % {
            "d": self.min_digits, "s": self.min_special,
        }
