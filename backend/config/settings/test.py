"""
Settings for the automated test suite.

Tests connect as the table OWNER (it needs to create the test database), then
every test switches to the restricted app role with `SET ROLE` (see
conftest.py). The tables use FORCE ROW LEVEL SECURITY, so the policies apply
exactly as they do in production.
"""

from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK, env

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME", default="ffm"),
        "USER": env("DB_OWNER_USER", default="ffm_owner"),
        "PASSWORD": env("DB_OWNER_PASSWORD", default="ffm_owner_password"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env.int("DB_PORT", default=5432),
        "ATOMIC_REQUESTS": True,
    }
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast tests
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
REFRESH_COOKIE_SECURE = False
FEATURE_ACCOUNTS = True  # module tests run with it on; test_modules.py turns it off

# Throttles are tested on purpose in their own test; keep them generous here.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        "user": "10000/min",
        "login": "10000/min",
        "register": "10000/min",
        "password_reset": "10000/min",
        "resend_verification": "10000/min",
        "invitation": "10000/min",
        "assistant": "10000/min",
    },
}
