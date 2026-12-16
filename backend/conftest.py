"""
Shared test fixtures.

The most important one is `_run_as_app_role`: tests connect as the table owner
(it must create the test database), so before each database test we switch to
the restricted "ffm_app" role with SET ROLE. The tables use FORCE ROW LEVEL
SECURITY, so every test sees exactly what the real API would see.
"""

import pytest
from django.conf import settings
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.households.services import create_household

PASSWORD = "Correct-Horse-42"


@pytest.fixture(autouse=True)
def _run_as_app_role(request):
    marker = request.node.get_closest_marker("django_db")
    if marker is None:
        yield
        return
    request.getfixturevalue("transactional_db" if marker.kwargs.get("transaction") else "db")
    with connection.cursor() as cursor:
        cursor.execute(f"SET ROLE {connection.ops.quote_name(settings.DB_APP_ROLE)}")
    yield
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache

    cache.clear()


@pytest.fixture
def api():
    return APIClient()


def make_user(email: str, verified: bool = True, **extra) -> User:
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        full_name=extra.pop("full_name", email.split("@")[0].title()),
        is_email_verified=verified,
        **extra,
    )


@pytest.fixture
def user_factory():
    return make_user


def login(client: APIClient, user: User) -> APIClient:
    """Authenticate the test client with a real access token."""
    from rest_framework_simplejwt.tokens import RefreshToken

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def alice():
    return make_user("alice@example.com", full_name="Alice Sharma")


@pytest.fixture
def bob():
    return make_user("bob@example.com", full_name="Bob Verma")


@pytest.fixture
def alice_household(alice):
    return create_household(user=alice, name="Sharma Family")


@pytest.fixture
def bob_household(bob):
    return create_household(user=bob, name="Verma Family")
