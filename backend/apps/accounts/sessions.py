"""
Helpers for the refresh-token cookie and for ending sessions.

Access token  -> returned in the JSON body, kept only in browser memory, lives 15 min.
Refresh token -> stored in an HttpOnly cookie (JavaScript cannot read it, so a
                 malicious script cannot steal it). Used only at /auth/refresh.
"""

from django.conf import settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


def set_refresh_cookie(response, refresh: RefreshToken | str) -> None:
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def revoke_all_sessions(user: User | str) -> int:
    """Blacklist every refresh token of a user: logs them out on every device."""
    user_id = getattr(user, "pk", user)
    count = 0
    for token in OutstandingToken.objects.filter(user_id=user_id):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        count += int(created)
    return count
