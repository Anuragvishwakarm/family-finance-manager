"""
Phase 14: tests generated from the URL list itself (design 13.1).

Every API address under /households/{id}/ is found automatically, so a new
endpoint is covered the moment it is added; nobody has to remember to write
these tests for it.

  1. Not logged in            -> 401 for every method
  2. Logged in, other family  -> 404 for every method (TC-ISO-01/03: no hint it exists)
  3. Member with no switches  -> 403 for every method that needs a permission
  4. Every method of every household view says which permission it needs
  5. Every table with a household_id column has FORCED row-level security
"""

import re
import uuid

import pytest
from django.db import connection
from django.urls import URLPattern, URLResolver, get_resolver

from apps.core.tenancy import household_context
from apps.households.access import HouseholdScopedMixin
from apps.households.models import Role
from apps.households.services import add_member
from conftest import login, make_user

METHODS = ("get", "post", "put", "patch", "delete")
OTHER_ID = "0190a000-0000-7000-8000-00000000abcd"


def _walk(patterns, prefix=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            cls = getattr(p.callback, "cls", None)
            if cls is not None and cls.__module__.startswith("apps."):
                yield prefix + str(p.pattern), cls, p.callback


def household_endpoints():
    rows = []
    for route, cls, callback in _walk(get_resolver().url_patterns):
        if not route.startswith("api/v1/households/<uuid:household_id>"):
            continue
        # A view can be reused with different initkwargs (e.g. action="suspend").
        view = cls(**getattr(callback, "view_initkwargs", {}))
        for m in METHODS:
            if hasattr(view, m) and m in view.http_method_names:
                rows.append((route, cls, view, m))
    return rows


ENDPOINTS = household_endpoints()


def fill(route: str, household_id) -> str:
    path = route.replace("<uuid:household_id>", str(household_id))
    path = re.sub(r"<uuid:\w+>", OTHER_ID, path)
    path = re.sub(r"<int:\w+>", "1", path)
    path = re.sub(r"<(?:str|slug)?:?\w+>", "x", path)
    return "/" + path.lstrip("^").rstrip("$")


def ids(rows):
    return [f"{m.upper()} {r}" for r, _, _, m in rows]


def test_found_a_sensible_number_of_endpoints():
    assert len(ENDPOINTS) > 100, len(ENDPOINTS)


@pytest.mark.django_db
@pytest.mark.parametrize("route,cls,view,method", ENDPOINTS, ids=ids(ENDPOINTS))
def test_anonymous_gets_401(api, alice_household, route, cls, view, method):
    response = getattr(api, method)(fill(route, alice_household.id), {}, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("route,cls,view,method", ENDPOINTS, ids=ids(ENDPOINTS))
def test_outsider_gets_404_everywhere(api, bob, alice_household, route, cls, view, method):
    login(api, bob)
    response = getattr(api, method)(fill(route, alice_household.id), {}, format="json")
    assert response.status_code == 404, response.content[:200]
    assert b"Sharma" not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("route,cls,view,method", ENDPOINTS, ids=ids(ENDPOINTS))
def test_member_without_switches_gets_403(api, alice, alice_household, route, cls, view, method):
    if not isinstance(view, HouseholdScopedMixin):
        pytest.skip("not a household-scoped view")
    needed = view.required_permissions.get(method.upper(), "missing")
    if needed is None:
        pytest.skip("open to every member by design")
    nobody = make_user("nobody@example.com")
    with household_context(alice_household.id):
        Role.objects.create(household=alice_household, code="nothing", name="No switches")
    add_member(household=alice_household, user=nobody, role_code="nothing", added_by=alice)
    login(api, nobody)
    response = getattr(api, method)(fill(route, alice_household.id), {}, format="json")
    assert response.status_code == 403, (needed, response.content[:200])


@pytest.mark.parametrize("route,cls,view,method", ENDPOINTS, ids=ids(ENDPOINTS))
def test_every_method_declares_its_permission(route, cls, view, method):
    assert isinstance(view, HouseholdScopedMixin), f"{cls.__name__} is not household-scoped"
    assert method.upper() in view.required_permissions, (
        f"{cls.__name__}.{method} has no entry in required_permissions"
    )


def test_no_permission_listed_for_a_method_that_does_not_exist():
    """Catches typos such as {"PUT": ...} on a view that only has patch()."""
    wrong = []
    for _route, cls, callback in _walk(get_resolver().url_patterns):
        view = cls(**getattr(callback, "view_initkwargs", {}))
        for method in getattr(view, "required_permissions", {}):
            if not hasattr(view, method.lower()):
                wrong.append(f"{cls.__name__}: {method}")
    assert wrong == []


@pytest.mark.django_db
def test_every_household_table_has_forced_rls_tc_iso_04():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT c.table_name
              FROM information_schema.columns c
              JOIN pg_class k ON k.relname = c.table_name AND k.relkind = 'r'
             WHERE c.column_name = 'household_id' AND c.table_schema = 'public'
               AND NOT (k.relrowsecurity AND k.relforcerowsecurity)
            """
        )
        unprotected = [r[0] for r in cursor.fetchall()]
    assert unprotected == []


@pytest.mark.django_db
def test_every_household_table_returns_zero_rows_without_context(alice_household):
    """TC-ISO-04 for every table at once: as the app role, no household set -> nothing."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name FROM information_schema.columns "
            "WHERE column_name = 'household_id' AND table_schema = 'public'"
        )
        tables = [r[0] for r in cursor.fetchall()]
        cursor.execute("SELECT set_config('app.household_id', '', true)")
        seen = {}
        for table in tables:
            cursor.execute(f'SELECT count(*) FROM "{table}"')  # nosec B608 - names from catalog
            seen[table] = cursor.fetchone()[0]
    assert len(tables) > 20
    assert {t: n for t, n in seen.items() if n} == {}


def test_uuid_placeholder_is_valid():
    uuid.UUID(OTHER_ID)
