"""
Authentication API (design part 2.1 and 8.2):

    POST /api/v1/auth/register
    POST /api/v1/auth/verify-email
    POST /api/v1/auth/resend-verification
    POST /api/v1/auth/login
    POST /api/v1/auth/refresh
    POST /api/v1/auth/logout
    POST /api/v1/auth/password/forgot
    POST /api/v1/auth/password/reset
    GET/PATCH /api/v1/me
    POST /api/v1/me/change-password
"""

from django.conf import settings
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit import services as audit
from apps.core.views import TenantAPIView, TenantContextMixin

from . import lockout
from .models import User, normalize_email
from .serializers import (
    AccessTokenResponseSerializer,
    ChangePasswordSerializer,
    EmailSerializer,
    LoginSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
    TokenSerializer,
    UserSerializer,
)
from .sessions import clear_refresh_cookie, revoke_all_sessions, set_refresh_cookie
from .tasks import send_password_reset_email, send_verification_email
from .tokens import InvalidToken, read_email_verification_token

GENERIC_EMAIL_SENT = "If an account exists for this email, we have sent a link to it."


class NotAuthenticated(exceptions.AuthenticationFailed):
    default_code = "invalid_credentials"


class LoginLocked(exceptions.Throttled):
    default_detail = "Too many failed attempts. Please try again in 15 minutes."
    default_code = "login_locked"


def client_ip(request) -> str:
    return request.META.get("REMOTE_ADDR", "")


def issue_session(user: User) -> tuple[RefreshToken, str]:
    refresh = RefreshToken.for_user(user)
    return refresh, str(refresh.access_token)


class PublicView(TenantAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]

    def get_authenticate_header(self, request):
        # Lets wrong-password answers be 401 (not 403) although these views
        # do not read the Authorization header.
        return 'Bearer realm="api"'


class RegisterView(PublicView):
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        audit.record("user.registered", request=request, actor=user, entity=user)
        # Queue the email only after the user row is safely committed.
        transaction.on_commit(lambda: send_verification_email.delay(str(user.pk)))
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class VerifyEmailView(PublicView):
    throttle_scope = "resend_verification"

    @extend_schema(request=TokenSerializer, responses={200: UserSerializer})
    def post(self, request):
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = read_email_verification_token(serializer.validated_data["token"])
        except InvalidToken as exc:
            raise exceptions.ValidationError({"token": [exc.message]}, code=exc.code) from exc
        user.is_email_verified = True
        user.email_verified_at = timezone.now()
        user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])
        audit.record("user.email_verified", request=request, actor=user, entity=user)
        return Response(UserSerializer(user).data)


class ResendVerificationView(PublicView):
    throttle_scope = "resend_verification"

    @extend_schema(request=EmailSerializer, responses={200: None})
    def post(self, request):
        serializer = EmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = normalize_email(serializer.validated_data["email"])
        user = User.objects.filter(email=email, is_email_verified=False, is_active=True).first()
        if user is not None:
            transaction.on_commit(lambda: send_verification_email.delay(str(user.pk)))
        # Same answer whether or not the account exists (no email discovery).
        return Response({"detail": GENERIC_EMAIL_SENT})


class LoginView(PublicView):
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: AccessTokenResponseSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = normalize_email(serializer.validated_data["email"])
        ip = client_ip(request)

        if lockout.is_locked(email, ip):
            raise LoginLocked(wait=settings.LOGIN_LOCKOUT_WINDOW_SECONDS)

        user = authenticate(request, email=email, password=serializer.validated_data["password"])
        restored = False
        if user is not None and user.status == User.Status.DELETION_PENDING:
            # Logging in during the 30 days cancels "delete my account".
            from apps.privacy.services import cancel_account_deletion

            cancel_account_deletion(user, request)
            restored = True
        if user is None or user.status != User.Status.ACTIVE:
            lockout.record_failure(email, ip)
            known = User.objects.filter(email=email).first()
            audit.record(
                "user.login_failed",
                request=request,
                actor=known,
                entity_type="user",
                entity_id=str(known.pk) if known else "",
                changes={"email": email},
            )
            # Returned, not raised, so the audit entry above is saved.
            return Response(
                {
                    "error": {
                        "code": "invalid_credentials",
                        "message": "Email or password is incorrect.",
                    }
                },
                status=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": 'Bearer realm="api"'},
            )

        lockout.reset(email, ip)
        refresh, access = issue_session(user)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        audit.record("user.login", request=request, actor=user, entity=user)
        body = {"access": access, "user": UserSerializer(user).data}
        if restored:
            body["deletion_cancelled"] = True
        response = Response(body)
        set_refresh_cookie(response, refresh)
        return response


class RefreshView(PublicView):
    """
    Swap the refresh cookie for a new access token. The refresh token is
    rotated (a new one replaces it) and the old one is blacklisted.

    Reuse detection: if someone presents a refresh token that was already
    used, it may have been stolen, so we log that user out everywhere.
    """

    throttle_classes = []

    @extend_schema(request=None, responses={200: AccessTokenResponseSerializer})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not raw:
            raise NotAuthenticated("Please log in again.", code="session_expired")

        serializer = TokenRefreshSerializer(data={"refresh": raw})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, exceptions.ValidationError, exceptions.AuthenticationFailed):
            # Return (not raise) so the revocation below is committed.
            self._handle_possible_reuse(raw)
            return self._session_expired_response()

        new_refresh = serializer.validated_data.get("refresh", raw)
        user_id = token_backend.decode(new_refresh, verify=True)["user_id"]
        user = User.objects.get(pk=user_id)
        response = Response(
            {"access": serializer.validated_data["access"], "user": UserSerializer(user).data}
        )
        set_refresh_cookie(response, new_refresh)
        return response

    @staticmethod
    def _handle_possible_reuse(raw: str) -> None:
        try:
            payload = token_backend.decode(raw, verify=True)  # checks signature + expiry
        except Exception:
            return
        if BlacklistedToken.objects.filter(token__jti=payload.get("jti")).exists():
            revoke_all_sessions(payload.get("user_id"))

    @staticmethod
    def _session_expired_response():
        response = Response(
            {"error": {"code": "session_expired", "message": "Please log in again."}},
            status=status.HTTP_401_UNAUTHORIZED,
        )
        clear_refresh_cookie(response)
        return response


class LogoutView(PublicView):
    throttle_classes = []

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass  # already expired or blacklisted: nothing to do
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class ForgotPasswordView(PublicView):
    throttle_scope = "password_reset"

    @extend_schema(request=EmailSerializer, responses={200: None})
    def post(self, request):
        serializer = EmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(
            email=normalize_email(serializer.validated_data["email"]), is_active=True
        ).first()
        if user is not None:
            transaction.on_commit(lambda: send_password_reset_email.delay(str(user.pk)))
        return Response({"detail": GENERIC_EMAIL_SENT})


class ResetPasswordView(PublicView):
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        invalid = exceptions.ValidationError(
            {"token": ["This reset link is not valid or has expired."]}, code="token_invalid"
        )
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data["uid"])))
        except (User.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            raise invalid from None
        if not default_token_generator.check_token(user, data["token"]):
            raise invalid
        try:
            password_validation.validate_password(data["new_password"], user=user)
        except DjangoValidationError as exc:
            raise exceptions.ValidationError({"new_password": exc.messages}) from exc

        user.set_password(data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        revoke_all_sessions(user)  # a password reset logs out every device
        audit.record("user.password_reset", request=request, actor=user, entity=user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(TenantContextMixin, generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "options", "head"]

    def get_object(self):
        return self.request.user


class ChangePasswordView(TenantAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ChangePasswordSerializer, responses={200: AccessTokenResponseSerializer})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        # Log out every other device, then give this device a fresh session.
        revoke_all_sessions(user)
        audit.record("user.password_changed", request=request, entity=user)
        refresh, access = issue_session(user)
        response = Response({"access": access, "user": UserSerializer(user).data})
        set_refresh_cookie(response, refresh)
        return response
