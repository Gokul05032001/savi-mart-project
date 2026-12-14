"""Django settings for Savomart SiteScout."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend,nginx"
    ).split(",")
    if h.strip()
]
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "DJANGO_CSRF_TRUSTED_ORIGINS",
        "http://localhost:5173,http://localhost,http://127.0.0.1",
    ).split(",")
    if o.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "rest_framework_gis",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "django_celery_results",
    "django_celery_beat",
    "apps.accounts",
    "apps.areas",
    "apps.scouting",
    "apps.properties",
    "apps.catchments",
    "apps.surveys",
    "apps.reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.DemoUserMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.environ.get("POSTGRES_DB", "sitescout"),
        "USER": os.environ.get("POSTGRES_USER", "sitescout"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "sitescout"),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

AUTH_USER_MODEL = "accounts.User"

# Hackathon / demo: allow simple shared passwords like "password".
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOW_ALL_ORIGINS = DEBUG
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost",
    "http://127.0.0.1",
]
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "x-demo-user-id",
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Savomart SiteScout API",
    "DESCRIPTION": "Retail expansion intelligence for Chennai",
    "VERSION": "1.0.0",
}

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")

if os.environ.get("DJANGO_USE_LOCMEM_CACHE", "").lower() in ("1", "true", "yes"):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "sitescout-tests",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": os.environ.get("REDIS_CACHE_URL", "redis://redis:6379/2"),
        }
    }

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/1")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_RESULT_EXTENDED = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# Integrations
SAVOMART_STORES_API_URL = os.environ.get(
    "SAVOMART_STORES_API_URL",
    "https://internal-service.savomart.in/bridge/api/store/list?is_operational=True",
)
SAVOMART_STORES_TOKEN = os.environ.get("SAVOMART_STORES_TOKEN", "")
SAVOMART_STORES_USE_DEMO_FALLBACK = os.environ.get(
    "SAVOMART_STORES_USE_DEMO_FALLBACK", "True"
).lower() in ("1", "true", "yes")

OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org")
OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org")
GEO_CACHE_TTL_SECONDS = int(os.environ.get("GEO_CACHE_TTL_SECONDS", "86400"))
GEO_USER_AGENT = os.environ.get(
    "GEO_USER_AGENT", "SavomartSiteScout/1.0 (hackathon-demo)"
)

AREA_SCORE_WEIGHTS = {
    "residential": float(os.environ.get("AREA_WEIGHT_RESIDENTIAL", "0.30")),
    "commercial": float(os.environ.get("AREA_WEIGHT_COMMERCIAL", "0.20")),
    "accessibility": float(os.environ.get("AREA_WEIGHT_ACCESSIBILITY", "0.20")),
    "competition": float(os.environ.get("AREA_WEIGHT_COMPETITION", "0.15")),
    "proximity": float(os.environ.get("AREA_WEIGHT_PROXIMITY", "0.15")),
}

CATCHMENT_REUSE_MAX_AGE_DAYS = int(os.environ.get("CATCHMENT_REUSE_MAX_AGE_DAYS", "90"))
CATCHMENT_REUSE_MIN_OVERLAP = float(os.environ.get("CATCHMENT_REUSE_MIN_OVERLAP", "0.6"))
CATCHMENT_REUSE_MIN_COMPLETENESS = float(
    os.environ.get("CATCHMENT_REUSE_MIN_COMPLETENESS", "0.8")
)
PROPERTY_DUPLICATE_RADIUS_M = float(os.environ.get("PROPERTY_DUPLICATE_RADIUS_M", "50"))

LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "none")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")

# Greater Chennai bounding box (lon_min, lat_min, lon_max, lat_max)
CHENNAI_BBOX = (80.0, 12.8, 80.4, 13.3)
CHENNAI_CENTER = (80.2707, 13.0827)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "apps": {"level": "INFO"},
        "integrations": {"level": "INFO"},
    },
}
