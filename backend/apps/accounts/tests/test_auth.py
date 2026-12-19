import re

import pytest
from django.core import mail
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.accounts.tokens import make_email_verification_token
from conftest import PASSWORD, login, make_user

pytestmark = pytest.mark.django_db

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
VERIFY = "/api/v1/auth/verify-email"
COOKIE = "ffm_refresh"


def register(api, email="neha@example.com", password="Saving-For-Goa-26", name="Neha Gupta"):
    return api.post(
        REGISTER,
        {"email": email, "password": password, "full_name": name, "accept_privacy": True},
    )


# --- Registration ---------------------------------------------------------


def test_register_creates_unverified_user_and_sends_email(api, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = register(api, email="Neha@Example.com")
    assert response.status_code == 201, response.data
    assert response.data["email"] == "neha@example.com"  # stored lower-case
    assert response.data["is_email_verified"] is False
    assert "password" not in response.data
    assert len(mail.outbox) == 1
    assert "/verify-email?token=" in mail.outbox[0].body


def test_register_rejects_duplicate_email_case_insensitively(api):
    make_user("neha@example.com")
    response = register(api, email="NEHA@example.com")
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "email" in response.data["error"]["fields"]


@pytest.mark.parametrize(
    "password",
    ["short1!", "password123", "1234567890123", "nehagupta-example"],
    ids=["too-short", "common", "numeric", "similar-to-email"],
)
def test_register_rejects_weak_passwords(api, password):
    response = register(api, email="nehagupta@example.com", password=password)
    assert response.status_code == 400
    assert "password" in response.data["error"]["fields"]


# --- Email verification ---------------------------------------------------


def test_verify_email_link_works_once(api):
    user = make_user("ravi@example.com", verified=False)
    token = make_email_verification_token(user)

    first = api.post(VERIFY, {"token": token})
    assert first.status_code == 200
    user.refresh_from_db()
    assert user.is_email_verified

    second = api.post(VERIFY, {"token": token})
    assert second.status_code == 400  # reuse is refused


def test_verify_email_link_expires(api, settings):
    user = make_user("ravi@example.com", verified=False)
    token = make_email_verification_token(user)
    settings.EMAIL_VERIFICATION_MAX_AGE = -1
    response = api.post(VERIFY, {"token": token})
    assert response.status_code == 400
    assert "expired" in str(response.data["error"]["fields"]["token"])


def test_verify_email_rejects_tampered_token(api):
    response = api.post(VERIFY, {"token": "not-a-real-token"})
    assert response.status_code == 400


def test_resend_verification_does_not_reveal_accounts(api, django_capture_on_commit_callbacks):
    make_user("ravi@example.com", verified=False)
    with django_capture_on_commit_callbacks(execute=True):
        known = api.post("/api/v1/auth/resend-verification", {"email": "ravi@example.com"})
        unknown = api.post("/api/v1/auth/resend-verification", {"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.data == unknown.data
    assert len(mail.outbox) == 1


# --- Login, lockout, unverified users --------------------------------------


def test_login_returns_access_token_and_httponly_refresh_cookie(api, alice):
    response = api.post(LOGIN, {"email": "ALICE@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.data["access"]
    assert response.data["user"]["email"] == "alice@example.com"
    cookie = response.cookies[COOKIE]
    assert cookie["httponly"]
    assert cookie["path"] == "/api/v1/auth/"
    assert "refresh" not in response.data  # never exposed to JavaScript


def test_login_wrong_password(api, alice):
    response = api.post(LOGIN, {"email": "alice@example.com", "password": "wrong-password!"})
    assert response.status_code == 401
    assert response.data["error"]["code"] == "invalid_credentials"


def test_login_locks_after_five_failures(api, alice):
    for _ in range(5):
        api.post(LOGIN, {"email": "alice@example.com", "password": "wrong-password!"})
    response = api.post(LOGIN, {"email": "alice@example.com", "password": PASSWORD})
    assert response.status_code == 429
    assert response.data["error"]["code"] == "login_locked"


def test_unverified_user_can_log_in_but_not_create_household(api):
    make_user("new@example.com", verified=False)
    response = api.post(LOGIN, {"email": "new@example.com", "password": PASSWORD})
    assert response.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    assert api.get("/api/v1/me").status_code == 200
    blocked = api.post("/api/v1/households", {"name": "Test"})
    assert blocked.status_code == 403
    assert blocked.data["error"]["code"] == "email_not_verified"


def test_requests_without_token_are_rejected(api):
    assert api.get("/api/v1/me").status_code == 401
    assert api.get("/api/v1/households").status_code == 401


# --- Refresh rotation, reuse detection, logout -----------------------------


def test_refresh_rotates_cookie(api, alice):
    api.post(LOGIN, {"email": "alice@example.com", "password": PASSWORD})
    old = api.cookies[COOKIE].value
    response = api.post(REFRESH)
    assert response.status_code == 200
    assert response.data["access"]
    assert api.cookies[COOKIE].value != old


def test_reusing_old_refresh_token_logs_out_everywhere(api, alice):
    api.post(LOGIN, {"email": "alice@example.com", "password": PASSWORD})
    stolen = api.cookies[COOKIE].value
    assert api.post(REFRESH).status_code == 200
    current = api.cookies[COOKIE].value

    api.cookies[COOKIE] = stolen  # attacker replays the old token
    replay = api.post(REFRESH)
    assert replay.status_code == 401
    assert replay.data["error"]["code"] == "session_expired"

    api.cookies[COOKIE] = current  # the real user's newer token is now dead too
    assert api.post(REFRESH).status_code == 401


def test_logout_revokes_refresh_token(api, alice):
    api.post(LOGIN, {"email": "alice@example.com", "password": PASSWORD})
    token = api.cookies[COOKIE].value
    assert api.post(LOGOUT).status_code == 204
    api.cookies[COOKIE] = token
    assert api.post(REFRESH).status_code == 401


def test_refresh_without_cookie(api):
    assert api.post(REFRESH).status_code == 401


# --- Password reset and change -----------------------------------------------


def test_forgot_password_is_enumeration_safe_and_reset_ends_sessions(
    api, alice, django_capture_on_commit_callbacks
):
    old_refresh = str(RefreshToken.for_user(alice))
    with django_capture_on_commit_callbacks(execute=True):
        known = api.post("/api/v1/auth/password/forgot", {"email": "alice@example.com"})
        unknown = api.post("/api/v1/auth/password/forgot", {"email": "ghost@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.data == unknown.data
    assert len(mail.outbox) == 1

    uid, token = re.search(r"uid=([^&]+)&token=(\S+)", mail.outbox[0].body).groups()
    reset = api.post(
        "/api/v1/auth/password/reset",
        {"uid": uid, "token": token, "new_password": "A-Brand-New-Secret-9"},
    )
    assert reset.status_code == 204
    assert api.post(LOGIN, {"email": "alice@example.com", "password": PASSWORD}).status_code == 401
    ok = api.post(LOGIN, {"email": "alice@example.com", "password": "A-Brand-New-Secret-9"})
    assert ok.status_code == 200

    api.cookies[COOKIE] = old_refresh
    assert api.post(REFRESH).status_code == 401  # old session ended

    again = api.post(
        "/api/v1/auth/password/reset",
        {"uid": uid, "token": token, "new_password": "Another-New-Secret-9"},
    )
    assert again.status_code == 400  # link cannot be reused


def test_change_password(api, alice):
    login(api, alice)
    wrong = api.post(
        "/api/v1/me/change-password",
        {"current_password": "nope-nope-nope", "new_password": "Totally-New-Pass-77"},
    )
    assert wrong.status_code == 400
    ok = api.post(
        "/api/v1/me/change-password",
        {"current_password": PASSWORD, "new_password": "Totally-New-Pass-77"},
    )
    assert ok.status_code == 200
    assert ok.data["access"]
    alice.refresh_from_db()
    assert alice.check_password("Totally-New-Pass-77")


def test_me_profile_update_cannot_change_email(api, alice):
    login(api, alice)
    response = api.patch("/api/v1/me", {"full_name": "Alice S.", "email": "evil@example.com"})
    assert response.status_code == 200
    alice.refresh_from_db()
    assert alice.full_name == "Alice S."
    assert alice.email == "alice@example.com"


def test_users_table_stores_argon2_or_test_hash_never_plaintext(alice):
    assert User.objects.get(pk=alice.pk).password != PASSWORD
