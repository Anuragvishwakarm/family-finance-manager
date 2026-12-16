from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission


class EmailNotVerified(PermissionDenied):
    default_detail = "Please verify your email address first."
    default_code = "email_not_verified"


class IsEmailVerified(BasePermission):
    """Unverified users can log in, but can only see "verify your email"."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if not user.is_email_verified:
            raise EmailNotVerified()
        return True
