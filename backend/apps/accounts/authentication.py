"""
JWT login that also checks the account is still active.

SimpleJWT on its own only checks `is_active`. A suspended account (or one
waiting to be deleted) must stop working at once, not when its 15-minute access
token runs out. Loading the user already costs one query, so this is free.
"""

from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication


class ActiveUserJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.status != user.Status.ACTIVE:
            raise exceptions.AuthenticationFailed(
                "This account is not active. Please log in again.", code="account_inactive"
            )
        return user


# Tell the API docs (drf-spectacular) this is the usual Bearer JWT scheme.
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme  # noqa: E402


class ActiveUserJWTScheme(SimpleJWTScheme):
    target_class = "apps.accounts.authentication.ActiveUserJWTAuthentication"
