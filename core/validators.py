from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

# Ta sama lista jest w register.html.
PASSWORD_RULES = [
    ('lower', "małą literę", lambda c: c.islower()),
    ('upper', "wielką literę", lambda c: c.isupper()),
    ('digit', "cyfrę", lambda c: c.isdigit()),
    ('special', "znak specjalny (np. ! ? # @ $ %)", lambda c: not c.isalnum() and not c.isspace()),
]


class PasswordComplexityValidator:
    """Mała i wielka litera, cyfra i znak specjalny."""

    def validate(self, password, user=None):
        missing = [label for _, label, test in PASSWORD_RULES if not any(test(c) for c in password)]
        if missing:
            raise ValidationError(
                "Hasło musi zawierać co najmniej: %(missing)s.",
                code='password_too_simple',
                params={'missing': ", ".join(missing)},
            )

    def get_help_text(self):
        return "Hasło musi zawierać małą i wielką literę, cyfrę oraz znak specjalny."


def validate_forum_image(file):
    """Limit rozmiaru i liczby pikseli (ochrona przed decompression bomb)."""
    max_mb = getattr(settings, 'FORUM_IMAGE_MAX_MB', 5)
    if file.size > max_mb * 1024 * 1024:
        raise ValidationError("Zdjęcie jest za duże (maks. %(mb)s MB).", code='image_too_large',
                              params={'mb': max_mb})

    max_mp = getattr(settings, 'FORUM_IMAGE_MAX_MEGAPIXELS', 40)
    try:
        file.seek(0)
        with Image.open(file) as img:  # czyta tylko nagłówek
            width, height = img.size
    except Exception:
        raise ValidationError("Plik nie jest prawidłowym obrazem.", code='invalid_image')
    finally:
        file.seek(0)
    if width * height > max_mp * 1_000_000:
        raise ValidationError("Zdjęcie ma za dużą rozdzielczość (maks. %(mp)s megapikseli).",
                              code='image_too_many_pixels', params={'mp': max_mp})
