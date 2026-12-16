import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return str(env(name, default)).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    return [item.strip() for item in env(name, default).split(',') if item.strip()]


# Lokalnie SQLite i DEBUG; na AWS DJANGO_ENV=production, zmienne z SSM (deploy/load_ssm_env.py).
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
    'core.middleware.HealthCheckMiddleware',  # przed kontrolą ALLOWED_HOSTS
    'django.middleware.security.SecurityMiddleware',
    'core.middleware.SecurityHeadersMiddleware',
    'core.middleware.RejectNullBytesMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.session_monitor.SessionActivityMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

if not IS_PRODUCTION:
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

if env('DB_HOST'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'HOST': env('DB_HOST'),
            'PORT': env('DB_PORT', '5432'),
            'NAME': env('DB_NAME', 'deadlock'),
            'USER': env('DB_USER', 'deadlock'),
            'PASSWORD': env('DB_PASSWORD', ''),
            'CONN_MAX_AGE': 60,
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': {'sslmode': env('DB_SSLMODE', 'require')},
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
]

# Te same wymagania są opisane w register.html.
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
    {'NAME': 'core.validators.PasswordComplexityValidator'},
]

FORUM_IMAGE_MAX_MB = 5
FORUM_IMAGE_MAX_MEGAPIXELS = 40

SESSION_COOKIE_AGE = 7200  # 2 h bezczynności
SESSION_SAVE_EVERY_REQUEST = True  # każde żądanie przedłuża sesję
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True

LANGUAGE_CODE = 'pl-pl'
TIME_ZONE = 'Europe/Warsaw'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'
                    if IS_PRODUCTION else 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
if AWS_STORAGE_BUCKET_NAME:
    # Dostęp do S3 przez rolę IAM instancji.
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3.S3Storage'}
    AWS_S3_REGION_NAME = env('AWS_REGION')
    AWS_DEFAULT_ACL = None
    AWS_QUERYSTRING_AUTH = True
    AWS_S3_FILE_OVERWRITE = False

if IS_PRODUCTION:
    # TLS kończy się na ALB, który przekazuje X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool('DJANGO_SSL_REDIRECT', False)
    SECURE_REDIRECT_EXEMPT = [r'^health/$']
    SECURE_HSTS_SECONDS = int(env('DJANGO_HSTS_SECONDS', '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'

    LOGGING = {
        'version': 1,
        'disable_existing_loggers': False,
        'handlers': {'console': {'class': 'logging.StreamHandler'}},
        'root': {'handlers': ['console'], 'level': env('DJANGO_LOG_LEVEL', 'INFO')},
    }

# Nagłówki bezpieczeństwa (core.middleware.SecurityHeadersMiddleware)
_IMG_SOURCES = ["'self'", 'data:', 'https://assets-bucket.deadlock-api.com',
                'https://api.deadlock-api.com', 'https://ui-avatars.com']
if AWS_STORAGE_BUCKET_NAME:
    _IMG_SOURCES += [f'https://{AWS_STORAGE_BUCKET_NAME}.s3.{env("AWS_REGION", "eu-north-1")}.amazonaws.com',
                     f'https://{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com']

CONTENT_SECURITY_POLICY = '; '.join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "style-src-attr 'unsafe-inline'",
    f"img-src {' '.join(_IMG_SOURCES)}",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

SECURITY_HEADERS = {
    'Content-Security-Policy': CONTENT_SECURITY_POLICY,
    'Permissions-Policy': 'accelerometer=(), camera=(), geolocation=(), gyroscope=(), '
                          'magnetometer=(), microphone=(), payment=(), usb=()',
    'Cross-Origin-Resource-Policy': 'same-origin',
    'Cross-Origin-Embedder-Policy': 'credentialless',
}
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
WHITENOISE_ALLOW_ALL_ORIGINS = False

# Limit nieudanych prób logowania (core/login_limit.py)
LOGIN_ATTEMPTS_LIMIT = 5        # na login
LOGIN_IP_ATTEMPTS_LIMIT = 20    # na adres IP
LOGIN_LOCKOUT_MINUTES = 15
LOGIN_TRUSTED_PROXIES = int(env('DJANGO_TRUSTED_PROXIES', '0'))  # 1 za ALB
CDN_ORIGIN_SECRET = env('DJANGO_CDN_ORIGIN_SECRET', '')  # nagłówek X-Origin-Verify z CloudFront

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'index'
LOGOUT_REDIRECT_URL = 'index'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
