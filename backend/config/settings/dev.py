"""Local development settings."""

from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK, env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
# Plain http://localhost in development, so the refresh cookie cannot be "Secure".
REFRESH_COOKIE_SECURE = env.bool("REFRESH_COOKIE_SECURE", default=False)

# The production limits (e.g. 3 sign-ups per hour per IP) get in the way while
# testing on your own computer, so development uses generous limits.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        "user": "1000/min",
        "login": "60/min",
        "register": "60/hour",
        "password_reset": "60/hour",
        "resend_verification": "60/hour",
        "invitation": "600/hour",
        "assistant": "60/min",
    },
}
