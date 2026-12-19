"""
The Super Admin console needs BOTH the platform flag on the account AND a
fresh two-factor check: the access token must carry the claim "pa2fa", which
only POST /admin/2fa/verify adds (design 2.17: mandatory two-factor).
"""

from rest_framework.permissions import BasePermission

ADMIN_CLAIM = "pa2fa"


def has_admin_session(request) -> bool:
    user = getattr(request, "user", None)
    token = getattr(request, "auth", None)
    if not (user and user.is_authenticated and getattr(user, "is_platform_admin", False)):
        return False
    try:
        return bool(token and token.get(ADMIN_CLAIM))
    except AttributeError:
        return False


class IsPlatformAdmin(BasePermission):
    message = "Super Admin only."

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.is_platform_admin
        )


class HasAdminSession(BasePermission):
    message = "Enter the code from your authenticator app to open the Super Admin console."
    code = "admin_2fa_required"

    def has_permission(self, request, view):
        return has_admin_session(request)
