"""
Cross-household access tests: the most important tests in the project.

They prove both locks work:
  Lock 1 (Python): the API refuses households you are not a member of (404).
  Lock 2 (PostgreSQL RLS): even code that forgets to filter can only see and
          write rows of the household set with SET LOCAL app.household_id.
"""

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.urls import get_resolver

from apps.core.tenancy import (
    current_household_id,
    household_context,
    set_household_context,
)
from apps.core.views import TenantContextMixin
from apps.households.models import (
    Household,
    HouseholdMember,
    HouseholdSettings,
    Role,
    RolePermission,
)
from apps.households.services import add_member
from conftest import login, make_user

db = pytest.mark.django_db


def url(household, suffix=""):
    return f"/api/v1/households/{household.id}{suffix}"


# --- Lock 1: the API ---------------------------------------------------------


@db
@pytest.mark.parametrize("method,suffix", [("get", ""), ("patch", ""), ("get", "/members")])
def test_outsider_gets_404_for_another_household(api, bob, alice_household, method, suffix):
    login(api, bob)
    response = getattr(api, method)(url(alice_household, suffix), {"name": "Hacked"})
    assert response.status_code == 404  # not 403: outsiders cannot learn it exists
    assert response.data["error"]["code"] == "household_not_found"


@db
def test_unknown_household_also_404(api, alice):
    login(api, alice)
    response = api.get("/api/v1/households/0190a000-0000-7000-8000-000000000000")
    assert response.status_code == 404


@db
def test_removed_member_loses_access_immediately(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, bob)
    assert api.get(url(alice_household)).status_code == 200
    with household_context(alice_household.id):
        member.status = HouseholdMember.Status.REMOVED
        member.save(update_fields=["status"])
    assert api.get(url(alice_household)).status_code == 404


@db
def test_member_list_never_leaks_other_households(api, alice, bob, alice_household, bob_household):
    login(api, alice)
    emails = [m["email"] for m in api.get(url(alice_household, "/members")).data["results"]]
    assert emails == ["alice@example.com"]


# --- Lock 2: PostgreSQL Row-Level Security -----------------------------------


@db
def test_no_household_set_means_zero_rows(alice_household, bob_household):
    with transaction.atomic():
        set_household_context(None)
        assert Household.objects.count() == 0
        assert Role.objects.count() == 0
        assert HouseholdMember.objects.count() == 0
        assert RolePermission.objects.count() == 0
        assert HouseholdSettings.objects.count() == 0


@db
def test_rls_hides_other_household_even_without_python_filter(alice_household, bob_household):
    with household_context(alice_household.id):
        # Deliberately NO .filter(household=...) here: RLS alone must protect us.
        assert list(Household.objects.values_list("name", flat=True)) == ["Sharma Family"]
        assert {r.household_id for r in Role.objects.all()} == {alice_household.id}
        assert {m.household_id for m in HouseholdMember.objects.all()} == {alice_household.id}
        assert not Role.objects.filter(household_id=bob_household.id).exists()
        assert RolePermission.objects.filter(role__household_id=bob_household.id).count() == 0


@db
def test_rls_blocks_writing_into_another_household(alice, alice_household, bob_household):
    with household_context(alice_household.id):
        with pytest.raises(DatabaseError, match="row-level security"):
            with transaction.atomic():
                Role.objects.create(household_id=bob_household.id, code="spy", name="Spy")


@db
def test_rls_blocks_updating_another_household(alice_household, bob_household):
    with household_context(alice_household.id):
        updated = Household.objects.filter(id=bob_household.id).update(name="Hacked")
    assert updated == 0
    with household_context(bob_household.id):
        assert Household.objects.get().name == "Verma Family"


@db
def test_member_cannot_point_at_role_of_another_household(
    alice, bob, alice_household, bob_household
):
    with household_context(bob_household.id):
        bob_admin_role_id = Role.objects.get(code="admin").id
    newcomer = make_user("newcomer@example.com")
    with household_context(alice_household.id):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                HouseholdMember.objects.create(
                    household_id=alice_household.id, user=newcomer, role_id=bob_admin_role_id
                )


@db
def test_tenant_context_requires_a_transaction():
    assert not connection.in_atomic_block or True  # pytest-django wraps tests
    # Leave the test transaction's guard aside: call with an explicit check.
    connection.in_atomic_block, saved = False, connection.in_atomic_block
    try:
        with pytest.raises(RuntimeError):
            set_household_context("0190a000-0000-7000-8000-000000000000")
    finally:
        connection.in_atomic_block = saved


@db
def test_household_context_restores_previous_value(alice_household, bob_household):
    with household_context(alice_household.id):
        with household_context(bob_household.id):
            assert current_household_id() == str(bob_household.id)
        assert current_household_id() == str(alice_household.id)


@db
def test_app_role_is_not_owner_superuser_or_bypassrls():
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        assert cursor.fetchone() == (False, False)
        cursor.execute(
            "SELECT count(*) FROM pg_class c JOIN pg_roles r ON r.oid = c.relowner "
            "WHERE c.relname = 'households' AND r.rolname = current_user"
        )
        assert cursor.fetchone()[0] == 0


@db
def test_every_household_table_has_forced_rls():
    tables = [
        "households",
        "household_members",
        "roles",
        "role_permissions",
        "member_permission_overrides",
        "household_settings",
    ]
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity "
            "AND relname = ANY(%s)",
            [tables],
        )
        assert sorted(r[0] for r in cursor.fetchall()) == sorted(tables)


# --- The SET LOCAL setting never outlives its request ------------------------


@pytest.mark.django_db(transaction=True)
def test_household_setting_is_gone_after_the_request(api, alice, alice_household):
    login(api, alice)
    assert api.get(url(alice_household)).status_code == 200
    # Same database connection, new transaction: nothing left behind.
    with transaction.atomic():
        assert current_household_id() == ""
        assert Household.objects.count() == 0


# --- Guard rail: every API view must reset the tenant context ----------------


def _all_views(patterns):
    for entry in patterns:
        if hasattr(entry, "url_patterns"):
            yield from _all_views(entry.url_patterns)
        else:
            view_class = getattr(entry.callback, "cls", None)
            if view_class is not None:
                yield entry.pattern, view_class


def test_every_api_view_uses_tenant_context_mixin():
    missing = [
        str(pattern)
        for pattern, view_class in _all_views(get_resolver().url_patterns)
        if not issubclass(view_class, TenantContextMixin)
        and view_class.__module__.startswith("apps.")
    ]
    assert missing == []


@pytest.mark.django_db(transaction=True)
def test_tc_iso_05_same_connection_household_a_then_b(
    api, alice, bob, alice_household, bob_household
):
    """Two requests on one reused connection: the second sees only its own household."""
    from apps.households.services import add_member

    add_member(household=bob_household, user=alice, role_code="viewer")
    login(api, alice)
    first = api.get(url(alice_household, "/members")).data["results"]
    second = api.get(url(bob_household, "/members")).data["results"]
    assert {m["email"] for m in first} == {"alice@example.com"}
    assert {m["email"] for m in second} == {"bob@example.com", "alice@example.com"}
    roles_a = api.get(url(alice_household, "/roles")).data
    roles_b = api.get(url(bob_household, "/roles")).data
    assert not {r["id"] for r in roles_a} & {r["id"] for r in roles_b}


@db
def test_invitation_and_people_tables_have_forced_rls():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity "
            "AND relname IN ('invitations', 'family_people', 'audit_logs')"
        )
        assert len(cursor.fetchall()) == 3
