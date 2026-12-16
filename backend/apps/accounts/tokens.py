"""
Signed, time-limited links for email verification (design part 2.1).

The link carries a value signed with the server's SECRET_KEY, so nobody can
forge one, and it stops working after EMAIL_VERIFICATION_MAX_AGE seconds.
Nothing needs to be stored in the database.
"""

from django.conf import settings
from django.core import signing

from .models import User

EMAIL_VERIFICATION_SALT = "accounts.email-verification"


class InvalidToken(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def make_email_verification_token(user: User) -> str:
    return signing.dumps({"uid": str(user.pk), "email": user.email}, salt=EMAIL_VERIFICATION_SALT)


def read_email_verification_token(token: str) -> User:
    try:
        data = signing.loads(
            token, salt=EMAIL_VERIFICATION_SALT, max_age=settings.EMAIL_VERIFICATION_MAX_AGE
        )
    except signing.SignatureExpired as exc:
        raise InvalidToken("token_expired", "This verification link has expired.") from exc
    except signing.BadSignature as exc:
        raise InvalidToken("token_invalid", "This verification link is not valid.") from exc

    user = User.objects.filter(pk=data.get("uid"), email=data.get("email")).first()
    if user is None:
        raise InvalidToken("token_invalid", "This verification link is not valid.")
    if user.is_email_verified:
        raise InvalidToken("token_used", "This email address is already verified.")
    return user
