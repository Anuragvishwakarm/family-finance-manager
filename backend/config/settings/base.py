"""
Base Django settings shared by every environment (dev, test, prod).

Values that change between environments (passwords, hosts, secrets) are read
from environment variables, so no secret is ever written into the code.
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Load backend/.env if it exists (local development without Docker).
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-only-insecure-secret-key-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# ---------------------------------------------------------------------------
# Applications. Our own code lives in apps/<name>; each app owns its tables.
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "corsheaders",
    # Our modular-monolith apps
    "apps.core",
    "apps.accounts",
    "apps.households",
    "apps.audit",
    "apps.catalog",
    "apps.ledger",
    "apps.notifications",
    "apps.budgets",
    "apps.bills",
    "apps.loans",
    "apps.projects",
    "apps.support",
    "apps.moneyaccounts",
    "apps.assistant",
    "apps.reports",
    "apps.recurring",
    "apps.subscriptions",
    "apps.platform",
    "apps.privacy",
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

ROOT_URLCONF = "config.urls"
APPEND_SLASH = False  # API URLs never end with "/"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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

# ---------------------------------------------------------------------------
# Database
#
# Two PostgreSQL users (design decision D5 / risk R1):
#   * DB_USER        -> "ffm_app": what the running API uses. It does NOT own
#                       the tables, so Row-Level Security always applies to it.
#   * the owner user -> "ffm_owner": only used to run migrations.
# The migrate step simply runs with DB_USER/DB_PASSWORD set to the owner.
#
# ATOMIC_REQUESTS wraps every API request in one database transaction. That is
# what makes `SET LOCAL app.household_id` safe: the setting disappears when
# the transaction ends, so it can never leak onto a reused connection.
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", default="ffm"),
        "USER": env("DB_USER", default="ffm_app"),
        "PASSWORD": env("DB_PASSWORD", default="ffm_app_password"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env.int("DB_PORT", default=5432),
        "ATOMIC_REQUESTS": True,
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
        "CONN_HEALTH_CHECKS": True,
    }
}
# The non-owner role that the API runs as. Migrations grant it table access.
DB_APP_ROLE = env("DB_APP_ROLE", default="ffm_app")
# Tables the app role may only INSERT into and read (never UPDATE or DELETE).
APPEND_ONLY_TABLES = ["audit_logs"]
# Invitation links stop working after 7 days.
INVITATION_TTL_DAYS = 7

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# ---------------------------------------------------------------------------
# Passwords: Argon2 hashing, at least 10 characters, not common, not similar
# to the email (design part 2.1).
# ---------------------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("email", "full_name")},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# Localisation: store in UTC, show in IST (design M13).
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-in"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.ActiveUserJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        # Per logged-in person. Raised only for load tests (API_USER_RATE).
        "user": env("API_USER_RATE", default="120/min"),
        "login": "5/min",
        "register": "3/hour",
        "password_reset": "3/hour",
        "resend_verification": "3/hour",
        "invitation": "30/hour",
        "assistant": "20/min",
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Family Finance Manager API",
    "DESCRIPTION": "REST API for the Family Finance Manager household finance app.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "MemberStatusEnum": "apps.households.models.HouseholdMember.Status",
        "HouseholdStatusEnum": "apps.households.models.Household.Status",
        "NatureEnum": "apps.catalog.models.Nature",
        "BillStatusEnum": "apps.bills.models.Bill.Status",
        "BudgetStatusEnum": ["OK", "WARNING", "OVER"],
        "ProjectStatusEnum": "apps.projects.models.Project.Status",
        "TransferStatusEnum": "apps.support.models.Transfer.Status",
        "ProjectTypeEnum": "apps.projects.models.Project.Type",
        "MoneyAccountKindEnum": "apps.moneyaccounts.models.MoneyAccount.Kind",
        "TransferPlanEnum": ["PENDING", "SENT"],
        "ExportStatusEnum": "apps.reports.models.ExportJob.Status",
        "ExportFormatEnum": "apps.reports.models.ExportJob.Format",
        "RecurringStatusEnum": "apps.recurring.models.RecurringRule.Status",
        "KindEnum": "apps.catalog.models.Kind",
        "SubscriptionStatusEnum": "apps.subscriptions.models.Subscription.Status",
        "SupportGrantStatusEnum": "apps.platform.models.SupportAccessGrant.Status",
        "UpcomingStatusEnum": "apps.recurring.models.UpcomingItem.Status",
        "RecurringFrequencyEnum": "apps.recurring.models.RecurringRule.Frequency",
    },
}

# ---------------------------------------------------------------------------
# JWT (design risk R5): 15 minute access token kept in browser memory;
# refresh token in an HttpOnly cookie, rotated on every use, old ones blacklisted.
# ---------------------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
}
REFRESH_COOKIE_NAME = "ffm_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = env.bool("REFRESH_COOKIE_SECURE", default=True)
REFRESH_COOKIE_SAMESITE = "Lax"

# Email verification links expire after this many seconds (48 hours).
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 48
# Password reset links expire after 1 hour.
PASSWORD_RESET_TIMEOUT = 60 * 60
# Login lockout: 5 failures in 15 minutes locks that email + IP for 15 minutes.
LOGIN_LOCKOUT_MAX_FAILURES = 5
LOGIN_LOCKOUT_WINDOW_SECONDS = 15 * 60

# Where links in emails point to (the Next.js frontend).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")

# --- Privacy (India's DPDP Act 2023, design 11.8) ---------------------------------
# Bump the version when the privacy notice text changes; people agree again.
PRIVACY_NOTICE_VERSION = "2026-12-18"
# How families pay for a paid plan until online payment is connected (shown on /plans).
# Optional modules (see apps/core/modules.py). Off = hidden, data kept.
FEATURE_ACCOUNTS = env.bool("FEATURE_ACCOUNTS", default=False)

PAYMENT_UPI_ID = env("PAYMENT_UPI_ID", default="")
PAYMENT_PAYEE_NAME = env("PAYMENT_PAYEE_NAME", default="")
PAYMENT_BANK_DETAILS = env("PAYMENT_BANK_DETAILS", default="")
PAYMENT_CONTACT_EMAIL = env("PAYMENT_CONTACT_EMAIL", default="")
DELETION_GRACE_DAYS = 30
# The named Grievance Officer shown on the privacy page. Set these before launch.
GRIEVANCE_OFFICER_NAME = env("GRIEVANCE_OFFICER_NAME", default="Grievance Officer")
GRIEVANCE_OFFICER_EMAIL = env("GRIEVANCE_OFFICER_EMAIL", default="grievance@example.com")
GRIEVANCE_OFFICER_ADDRESS = env("GRIEVANCE_OFFICER_ADDRESS", default="")

# ---------------------------------------------------------------------------
# CORS: in development the frontend proxies /api through Next.js, so the
# browser sees one origin. This list is only for direct calls.
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:3000"])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=["http://localhost:3000"])

# ---------------------------------------------------------------------------
# Redis: cache (lockouts, rate limits) and Celery broker.
# ---------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default=REDIS_URL)
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_TASK_ACKS_LATE = True
# Celery Beat: the nightly job at 00:30 India time (design 2.14 / 2.15) makes
# next month's bills, repeating-payment reminders and EMI / bill alerts.
CELERY_BEAT_SCHEDULE = {
    "daily-reminders": {
        "task": "apps.notifications.tasks.run_daily",
        "schedule": crontab(hour=0, minute=30),
    }
}

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
# Django 6.1 configures email with MAILERS (the old EMAIL_* settings are
# deprecated). In development this points at Mailpit, a fake inbox you can
# open in the browser at http://localhost:8025.
EMAIL_BACKEND_PATH = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
MAILERS = {"default": {"BACKEND": EMAIL_BACKEND_PATH}}
# Server details only make sense for the SMTP backend; other backends (console,
# locmem) reject unknown options.
if EMAIL_BACKEND_PATH.endswith("smtp.EmailBackend"):
    MAILERS["default"]["OPTIONS"] = {
        "host": env("EMAIL_HOST", default="localhost"),
        "port": env.int("EMAIL_PORT", default=1025),
        "username": env("EMAIL_HOST_USER", default=""),
        "password": env("EMAIL_HOST_PASSWORD", default=""),
        "use_tls": env.bool("EMAIL_USE_TLS", default=False),
    }
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Family Finance <no-reply@localhost>")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
