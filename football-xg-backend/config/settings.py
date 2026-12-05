import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from . import mongo

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_list(name, default=""):
    return [
        item.strip()
        for item in os.getenv(name, default).split(",")
        if item.strip()
    ]


def env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


INSECURE_SECRET_KEY = "django-insecure-local-development-only"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", INSECURE_SECRET_KEY)
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

if not DEBUG:
    # Production: refuse to start with development defaults.
    if SECRET_KEY == INSECURE_SECRET_KEY or len(SECRET_KEY) < 32:
        raise ImproperlyConfigured(
            "Set DJANGO_SECRET_KEY to a unique random value of 32+ characters."
        )
    if "*" in ALLOWED_HOSTS or not ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            "Set DJANGO_ALLOWED_HOSTS to the exact public host names."
        )

    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    # Let the platform health check reach the API over plain HTTP.
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    if env_bool("DJANGO_BEHIND_PROXY", True):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "3600"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_SUBDOMAINS", False)
    SECURE_HSTS_PRELOAD = False

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
# Bound request bodies; the largest valid request is a small JSON document.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv("DJANGO_MAX_REQUEST_BYTES", str(256 * 1024))
)

INSTALLED_APPS = [
    "django_mongodb_backend",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

LOOPBACK_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
CORS_ALLOWED_ORIGINS = list(
    dict.fromkeys(
        [
            *env_list("CORS_ALLOWED_ORIGINS"),
            *LOOPBACK_CORS_ORIGINS,
        ]
    )
)
if not DEBUG and any(
    not origin.startswith("https://") and origin not in LOOPBACK_CORS_ORIGINS
    for origin in CORS_ALLOWED_ORIGINS
):
    raise ImproperlyConfigured(
        "CORS_ALLOWED_ORIGINS must use https:// in production, except for "
        "localhost:5173 and 127.0.0.1:5173."
    )

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django_mongodb_backend",
        "HOST": mongo.django_host(),
        "NAME": mongo.database_name(),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django_mongodb_backend.fields.ObjectIdAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "api.authentication.SignedTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
    ],
    # Number of trusted reverse proxies in front of Django. Keep 0 locally;
    # set 1 behind a single platform proxy so each client gets its own bucket.
    "NUM_PROXIES": int(os.getenv("API_NUM_PROXIES", "0")),
    # Counters live in Django's cache (per process by default). Behind several
    # workers, configure a shared cache so the limits apply across all of them.
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("API_RATE_LIMIT", "120/min"),
        "login": os.getenv("AUTH_LOGIN_RATE_LIMIT", "10/min"),
        # Every call to the AI endpoint can cost provider quota, so it has a
        # short burst limit and a daily cap in addition to the default.
        "ai_burst": os.getenv("AI_RATE_LIMIT_BURST", "6/min"),
        "ai_daily": os.getenv("AI_RATE_LIMIT_DAILY", "200/day"),
    },
}
