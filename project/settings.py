"""
Django settings for the NOVA store (Django 5.2).

Every deployment-specific value is read from environment variables; see .env.example.
https://docs.djangoproject.com/en/5.2/ref/settings/
"""

from pathlib import Path
import os
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default):
    value = os.environ.get(name)
    return default if value is None or value.strip() == '' else value.strip().lower() in {'1', 'true', 'yes', 'on'}


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
# Secure by default: DEBUG is OFF unless explicitly enabled, so a forgotten variable can never expose
# debug pages in production. For local work set DJANGO_DEBUG=1 (`make run` / `make test` already do).
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dev-only-change-this-secret-key')
DEBUG = os.environ.get('DJANGO_DEBUG', '0').strip().lower() in {'1', 'true', 'yes'}
ALLOWED_HOSTS = [host.strip() for host in os.environ.get('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost').split(',') if host.strip()]
CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()]
if not DEBUG and SECRET_KEY == 'dev-only-change-this-secret-key':
    raise ImproperlyConfigured(
        'Set DJANGO_SECRET_KEY to a strong random value. For local development run with DJANGO_DEBUG=1.')

# Application definition

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'website.apps.WebsiteConfig',
    'account',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Serves collected static files from the Gunicorn process (Django's static() helper is a no-op when DEBUG=0).
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'project.urls'
LOGIN_URL = '/account/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'

# --- Authentication -------------------------------------------------------
# Sign in with username, e-mail or phone number (see account/backends.py).
AUTHENTICATION_BACKENDS = ['account.backends.IdentifierBackend']
PASSWORD_RESET_TIMEOUT = int(os.environ.get('PASSWORD_RESET_TIMEOUT', 3600))  # seconds
LOGIN_MAX_ATTEMPTS = int(os.environ.get('LOGIN_MAX_ATTEMPTS', 5))
LOGIN_LOCK_SECONDS = int(os.environ.get('LOGIN_LOCK_SECONDS', 900))
PASSWORD_RESET_MAX_REQUESTS = int(os.environ.get('PASSWORD_RESET_MAX_REQUESTS', 5))
PASSWORD_RESET_WINDOW_SECONDS = int(os.environ.get('PASSWORD_RESET_WINDOW_SECONDS', 3600))

# --- E-mail (password reset, security notices) -----------------------------
# Without EMAIL_HOST, messages are printed to the console instead of being sent.
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', '1').strip().lower() in {'1', 'true', 'yes'}
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'NOVA <no-reply@nova.local>')
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND') or (
    'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST
    else 'django.core.mail.backends.console.EmailBackend')

# --- Cache (login/reset throttling) ------------------------------------------
# Local memory is per process; set REDIS_URL so all Gunicorn workers share counters.
REDIS_URL = os.environ.get('REDIS_URL', '')
CACHES = {'default': (
    {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': REDIS_URL} if REDIS_URL
    else {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'})}

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'builtins': ['website.templatetags.iranian'],
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'website.context_processors.store_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'project.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases

# PostgreSQL is the only supported database (row-level locks keep stock and payments consistent).
# Connection details come from the environment; see .env.example.
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': os.environ.get('DB_NAME', 'nova_store'),
    'USER': os.environ.get('DB_USER', 'postgres'),
    'PASSWORD': os.environ.get('DB_PASSWORD', ''),
    'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
    'PORT': os.environ.get('DB_PORT', '5432'),
    'CONN_MAX_AGE': 60,
}}


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = 'fa-ir'

TIME_ZONE = 'Asia/Tehran'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('DJANGO_MEDIA_ROOT', str(BASE_DIR / 'media')))
STATICFILES_DIRS = [
    BASE_DIR / "statics",
]
# Compressed (gzip/brotli) static files without a manifest, so tests and dev never need collectstatic.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
WHITENOISE_USE_FINDERS = DEBUG

# --- HTTPS, cookies and CSRF ----------------------------------------------------
# One switch decides everything that depends on HTTPS. In production it is ON by default (secure by default);
# a plain-HTTP trial on localhost must say so explicitly with DJANGO_HTTPS=0 (docker compose does that for you,
# and `manage.py check --deploy` / the start-up banner will remind you it is not a production setup).
HTTPS_ENABLED = env_bool('DJANGO_HTTPS', not DEBUG)
BEHIND_HTTPS_PROXY = env_bool('DJANGO_BEHIND_HTTPS_PROXY', False)

X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'  # not sent on cross-site POSTs; still lets a payment-gateway redirect (GET) log in
SESSION_COOKIE_AGE = int(os.environ.get('DJANGO_SESSION_COOKIE_AGE', 60 * 60 * 24 * 14))
CSRF_COOKIE_SAMESITE = 'Lax'
# The CSRF token is also rendered into every form and into ``window.NOVA_CSRF`` for the product page script, so
# no JavaScript has to read the cookie: it can be HttpOnly.
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = 'website.views.common.csrf_failure'

if not DEBUG:
    # Cookies are "Secure" exactly when the site is served over HTTPS. Forcing Secure on a plain-HTTP trial would
    # make browsers drop the session and CSRF cookies, so login and every form would silently fail.
    SESSION_COOKIE_SECURE = HTTPS_ENABLED
    CSRF_COOKIE_SECURE = HTTPS_ENABLED
    SECURE_SSL_REDIRECT = HTTPS_ENABLED and env_bool('DJANGO_SECURE_SSL_REDIRECT', True)
    if BEHIND_HTTPS_PROXY:
        # Only enable when a trusted reverse proxy overwrites X-Forwarded-Proto (the bundled nginx does).
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    # HSTS only makes sense once HTTPS works; default to one hour so a mistake is short-lived. Raise it later.
    SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', '3600' if HTTPS_ENABLED else '0'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
    SECURE_HSTS_PRELOAD = False
    # Container/orchestrator health probes talk plain HTTP to the app and must not be redirected.
    SECURE_REDIRECT_EXEMPT = [r'^healthz/$']
    if HTTPS_ENABLED:
        _insecure = [origin for origin in CSRF_TRUSTED_ORIGINS if origin.startswith('http://')]
        if _insecure:
            raise ImproperlyConfigured(
                f'DJANGO_CSRF_TRUSTED_ORIGINS must use https:// when DJANGO_HTTPS is on (found {_insecure}).')

# HSTS preload is a deliberate, hard-to-undo opt-in (it hard-codes the domain into browsers), so it stays off.
SILENCED_SYSTEM_CHECKS = ['security.W021']

# --- Uploads ---------------------------------------------------------------------
# Hard limits enforced by Django before a view runs (nginx also caps the body at 10 MB).
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024      # non-file request body
DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000               # product form with many size/colour rows
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024      # bigger files are streamed to disk, never held in memory
FILE_UPLOAD_PERMISSIONS = 0o644                    # uploaded files are never executable
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755

# --- Public contact details (optional until verified by the store owner) ---
NOVA_SUPPORT_EMAIL = os.environ.get('NOVA_SUPPORT_EMAIL', '').strip()
NOVA_CONTACT_MAX_PER_HOUR = int(os.environ.get('NOVA_CONTACT_MAX_PER_HOUR', 5))
NOVA_CONTACT_REPLY_MAX_PER_HOUR = int(os.environ.get('NOVA_CONTACT_REPLY_MAX_PER_HOUR', 20))
# Number of reverse proxies in front of Gunicorn that WE control (docker compose: nginx = 1). Used to read the
# real client IP from X-Forwarded-For for rate limits. Keep 0 when Gunicorn is exposed directly.
NOVA_TRUSTED_PROXY_COUNT = int(os.environ.get('NOVA_TRUSTED_PROXY_COUNT', 0))
# Unpaid orders older than this are cancelled by the scheduler service and their stock is released.
NOVA_UNPAID_ORDER_MINUTES = int(os.environ.get('NOVA_UNPAID_ORDER_MINUTES', 30))
NOVA_STORE_INFO = {
    'phone': os.environ.get('NOVA_PHONE', '').strip(),
    'phone_href': os.environ.get('NOVA_PHONE_HREF', '').strip(),
    'whatsapp': os.environ.get('NOVA_WHATSAPP', '').strip(),
    'email': NOVA_SUPPORT_EMAIL,
    'instagram': os.environ.get('NOVA_INSTAGRAM', '').strip().lstrip('@'),
    'address': os.environ.get('NOVA_ADDRESS', '').strip(),
    'hours': os.environ.get('NOVA_HOURS', '').strip(),
}

# Free shipping is disabled by default. Set a positive threshold in .env to enable it.
NOVA_FREE_SHIPPING_THRESHOLD = int(os.environ.get('NOVA_FREE_SHIPPING_THRESHOLD', '0'))
# Two simple shop estimates, in Toman.
# as a fallback for the far-zone fee so existing deployments keep working.
NOVA_SHIPPING_NEAR_FEE = int(os.environ.get('NOVA_SHIPPING_NEAR_FEE', '45000'))
NOVA_SHIPPING_FAR_FEE = int(os.environ.get('NOVA_SHIPPING_FAR_FEE', '55000'))

# Estimates are not live carrier quotations; final postage depends on parcel weight
# and service. Near destinations are roughly within 180 km of Qom.
NOVA_SHIPPING_CITY_RATES = {
    'قم': NOVA_SHIPPING_NEAR_FEE, 'qom': NOVA_SHIPPING_NEAR_FEE,
    'تهران': NOVA_SHIPPING_NEAR_FEE, 'tehran': NOVA_SHIPPING_NEAR_FEE,
    'ساوه': NOVA_SHIPPING_NEAR_FEE, 'saveh': NOVA_SHIPPING_NEAR_FEE,
    'اراک': NOVA_SHIPPING_NEAR_FEE, 'arak': NOVA_SHIPPING_NEAR_FEE,
    'کاشان': NOVA_SHIPPING_NEAR_FEE, 'kashan': NOVA_SHIPPING_NEAR_FEE,
    'کرج': NOVA_SHIPPING_NEAR_FEE, 'karaj': NOVA_SHIPPING_NEAR_FEE,
    'یزد': NOVA_SHIPPING_FAR_FEE, 'yazd': NOVA_SHIPPING_FAR_FEE,
    'اصفهان': NOVA_SHIPPING_FAR_FEE, 'isfahan': NOVA_SHIPPING_FAR_FEE,
    'near': NOVA_SHIPPING_NEAR_FEE, 'far': NOVA_SHIPPING_FAR_FEE,
}
NOVA_NEAR_CITIES = {
    'قم', 'qom', 'تهران', 'tehran', 'ساوه', 'saveh',
    'اراک', 'arak', 'کاشان', 'kashan', 'کرج', 'karaj',
}

# --- Online payments ----------------------------------------------------------
# 'zarinpal' talks to Zarinpal (sandbox by default, so no real money moves until you opt in);
# 'fake' is an offline simulator for demos and tests and is refused in production on purpose.
_truthy = {'1', 'true', 'yes'}
NOVA_PAYMENT_GATEWAY = os.environ.get('NOVA_PAYMENT_GATEWAY', 'fake' if DEBUG else 'zarinpal').strip().lower()
ZARINPAL_SANDBOX = os.environ.get('ZARINPAL_SANDBOX', '1').strip().lower() in _truthy
ZARINPAL_MERCHANT_ID = os.environ.get('ZARINPAL_MERCHANT_ID', '').strip()
NOVA_PAYMENT_TIMEOUT = int(os.environ.get('NOVA_PAYMENT_TIMEOUT', 10))
# A started payment keeps its order alive this long, even when the unpaid-order timeout has passed.
NOVA_PAYMENT_GRACE_MINUTES = int(os.environ.get('NOVA_PAYMENT_GRACE_MINUTES', 15))
if NOVA_PAYMENT_GATEWAY not in {'fake', 'zarinpal'}:
    raise ImproperlyConfigured("NOVA_PAYMENT_GATEWAY must be 'zarinpal' or 'fake'.")
if NOVA_PAYMENT_GATEWAY == 'fake' and not DEBUG and os.environ.get('NOVA_ALLOW_FAKE_PAYMENTS', '0') != '1':
    raise ImproperlyConfigured(
        "The 'fake' payment gateway is for development. Use 'zarinpal', or set NOVA_ALLOW_FAKE_PAYMENTS=1 "
        'for a public demo that must never take real money.')
if NOVA_PAYMENT_GATEWAY == 'zarinpal' and not ZARINPAL_SANDBOX and not ZARINPAL_MERCHANT_ID:
    raise ImproperlyConfigured('Set ZARINPAL_MERCHANT_ID to use the live Zarinpal gateway (ZARINPAL_SANDBOX=0).')

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
