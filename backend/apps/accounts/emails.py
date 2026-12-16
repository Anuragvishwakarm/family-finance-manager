"""Plain-text emails sent by the accounts app."""

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import User
from .tokens import make_email_verification_token


def verification_email(user: User) -> tuple[str, str]:
    link = f"{settings.FRONTEND_URL}/verify-email?token={make_email_verification_token(user)}"
    subject = "Verify your email for Family Finance"
    body = (
        f"Hi {user.full_name},\n\n"
        "Welcome to Family Finance. Please confirm your email address by opening this link:\n\n"
        f"{link}\n\n"
        "The link works for 48 hours. If you did not sign up, you can ignore this email.\n"
    )
    return subject, body


def password_reset_email(user: User) -> tuple[str, str]:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
    subject = "Reset your Family Finance password"
    body = (
        f"Hi {user.full_name},\n\n"
        "Someone asked to reset the password for this account. To choose a new password, open:\n\n"
        f"{link}\n\n"
        "The link works for 1 hour. If this was not you, ignore this email; "
        "your password stays the same.\n"
    )
    return subject, body
