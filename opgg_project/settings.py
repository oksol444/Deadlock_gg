# opgg_project/settings.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

import os


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return str(env(name, default)).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    return [item.strip() for item in env(name, default).split(',') if item.strip()]


# ---------------------------------------------------------------------------
# Tryb pracy. Lokalnie (bez zmiennych środowiskowych) wszystko działa jak dotąd:
# SQLite, DEBUG=True. Na AWS ustawiamy DJANGO_ENV=production i resztę zmiennych
# (pobierane z AWS SSM Parameter Store przez deploy/load_ssm_env.py).
# ---------------------------------------------------------------------------
IS_PRODUCTION = env('DJANGO_ENV', 'development') == 'production'

SECRET_KEY = env('DJANGO_SECRET_KEY', 'django-insecure-deadlock-bsiaw-lab-prototype-key')
DEBUG = env_bool('DJANGO_DEBUG', not IS_PRODUCTION)
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS')

if IS_PRODUCTION and SECRET_KEY.startswith('django-insecure'):
    raise RuntimeError("Ustaw DJANGO_SECRET_KEY w środowisku produkcyjnym.")

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'core.middleware.HealthCheckMiddleware',              # /health/ dla ALB (przed sprawdzaniem ALLOWED_HOSTS)
    'django.middleware.security.SecurityMiddleware',
    'core.middleware.SecurityHeadersMiddleware',          # CSP, Permissions-Policy, izolacja (przed WhiteNoise)
    'whitenoise.middleware.WhiteNoiseMiddleware',         # pliki statyczne serwowane przez Gunicorna
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',          # Ochrona formularzy tokenami CSRF
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

if not IS_PRODUCTION:
    # Lokalnie pliki statyczne serwuje runserver; WhiteNoise potrzebny tylko na serwerze.
    MIDDLEWARE.remove('whitenoise.middleware.WhiteNoiseMiddleware')

ROOT_URLCONF = 'opgg_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'opgg_project.wsgi.application'

# Baza danych SQLite obsługiwana przez Django ORM
# Lokalnie SQLite; gdy ustawione DB_HOST -> PostgreSQL (AWS RDS), wspólna baza dla wszystkich instancji.
if env('DB_HOST'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'HOST': env('DB_HOST'),
            'PORT': env('DB_PORT', '5432'),
            'NAME': env('DB_NAME', 'deadlock'),
            'USER': env('DB_USER', 'deadlock'),
            'PASSWORD': env('DB_PASSWORD', ''),
            'CONN_MAX_AGE': 60,              # utrzymywanie połączeń między żądaniami
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': {'sslmode': env('DB_SSLMODE', 'require')},  # szyfrowane połączenie z RDS
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Hashowanie haseł algorytmem PBKDF2
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
]

# Wymagania haseł (rejestracja, zmiana hasła, createsuperuser). Lista jest też pokazana
# na stronie rejestracji - przy zmianie zaktualizuj core/templates/core/register.html.
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},  # nie jak login/e-mail
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},   # 20 000 popularnych haseł
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},  # nie same cyfry
    {'NAME': 'core.validators.PasswordComplexityValidator'},  # mała i wielka litera, cyfra, znak specjalny
]

# Zdjęcia na forum
FORUM_IMAGE_MAX_MB = 5
FORUM_IMAGE_MAX_MEGAPIXELS = 40

# Sesja Django ważna przez 14 dni
SESSION_COOKIE_AGE = 1209600
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True

LANGUAGE_CODE = 'pl-pl'
TIME_ZONE = 'Europe/Warsaw'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'      # python manage.py collectstatic (przy budowie obrazu AMI)
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Pliki statyczne: WhiteNoise (kompresja). Media (awatary, ikony): lokalny dysk albo S3,
# gdy ustawione AWS_STORAGE_BUCKET_NAME - plik wgrany na jednej instancji widzą wszystkie.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'
                    if IS_PRODUCTION else 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
if AWS_STORAGE_BUCKET_NAME:
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3.S3Storage'}
    AWS_S3_REGION_NAME = env('AWS_REGION')
    AWS_DEFAULT_ACL = None              # bucket prywatny
    AWS_QUERYSTRING_AUTH = True         # pliki serwowane przez czasowo podpisane linki
    AWS_S3_FILE_OVERWRITE = False
    # Dane logowania do S3 pochodzą z roli IAM instancji EC2 - żadnych kluczy w kodzie.

# ---------------------------------------------------------------------------
# HTTPS kończy się na load balancerze (certyfikat ACM). ALB przekazuje ruch do aplikacji
# po HTTP i dodaje nagłówek X-Forwarded-Proto - dzięki temu Django wie, że żądanie było szyfrowane.
# ---------------------------------------------------------------------------
if IS_PRODUCTION:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Przekierowanie HTTP->HTTPS robi ALB; tu opcjonalnie jako druga linia obrony.
    SECURE_SSL_REDIRECT = env_bool('DJANGO_SSL_REDIRECT', False)
    SECURE_REDIRECT_EXEMPT = [r'^health/$']
    # HSTS włącz (np. 31536000) dopiero, gdy HTTPS na domenie działa poprawnie.
    SECURE_HSTS_SECONDS = int(env('DJANGO_HSTS_SECONDS', '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'

    # Logi na standardowe wyjście - zbiera je systemd/journald (i opcjonalnie CloudWatch).
    LOGGING = {
        'version': 1,
        'disable_existing_loggers': False,
        'handlers': {'console': {'class': 'logging.StreamHandler'}},
        'root': {'handlers': ['console'], 'level': env('DJANGO_LOG_LEVEL', 'INFO')},
    }

# ---------------------------------------------------------------------------
# Nagłówki bezpieczeństwa (core/middleware.py: SecurityHeadersMiddleware) - wszystkie środowiska.
# ---------------------------------------------------------------------------
# Obrazy: ikony bohaterów i przedmiotów z API Deadlocka, awatary zastępcze i zdjęcia z S3.
_IMG_SOURCES = ["'self'", 'data:', 'https://assets-bucket.deadlock-api.com',
                'https://api.deadlock-api.com', 'https://ui-avatars.com']
if AWS_STORAGE_BUCKET_NAME:
    _IMG_SOURCES += [f'https://{AWS_STORAGE_BUCKET_NAME}.s3.{env("AWS_REGION", "eu-north-1")}.amazonaws.com',
                     f'https://{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com']

CONTENT_SECURITY_POLICY = '; '.join([
    "default-src 'self'",
    "script-src 'self'",                 # tylko skrypty z naszych plików - wstrzyknięty <script> się nie wykona
    "style-src 'self'",                  # arkusze stylów tylko z naszych plików
    "style-src-attr 'unsafe-inline'",    # atrybuty style="..." w szablonach (nie wykonują kodu)
    f"img-src {' '.join(_IMG_SOURCES)}",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",                # formularze wysyłają dane tylko do tej strony
    "frame-ancestors 'none'",            # strony nie da się osadzić w ramce (clickjacking)
])

SECURITY_HEADERS = {
    'Content-Security-Policy': CONTENT_SECURITY_POLICY,
    # Strona nie korzysta z kamery, mikrofonu, lokalizacji itp. - przeglądarka ich nie udostępni.
    'Permissions-Policy': 'accelerometer=(), camera=(), geolocation=(), gyroscope=(), '
                          'magnetometer=(), microphone=(), payment=(), usb=()',
    # Izolacja przed atakami typu Spectre: zasoby tylko dla tej strony, obce bez ciasteczek.
    'Cross-Origin-Resource-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'credentialless',
}
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
# WhiteNoise domyślnie pozwala innym stronom pobierać pliki statyczne (Access-Control-Allow-Origin: *).
WHITENOISE_ALLOW_ALL_ORIGINS = False

# Limit nieudanych prób logowania (core/login_limit.py)
LOGIN_ATTEMPTS_LIMIT = 5        # na jeden login w oknie czasu
LOGIN_IP_ATTEMPTS_LIMIT = 20    # z jednego adresu IP (wiele różnych loginów)
LOGIN_LOCKOUT_MINUTES = 15      # okno i czas blokady
# Ile zaufanych proxy stoi przed aplikacją (ALB = 1). Wtedy IP klienta brane jest
# z nagłówka X-Forwarded-For, który dopisuje ALB, a nie z REMOTE_ADDR (= adres ALB).
LOGIN_TRUSTED_PROXIES = int(env('DJANGO_TRUSTED_PROXIES', '0'))

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'index'
LOGOUT_REDIRECT_URL = 'index'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'