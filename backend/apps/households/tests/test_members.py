"""Member management and the TC-PERM style permission checks for Phase 6."""

import pytest

from apps.core.tenancy import household_context
from apps.households.models import Role
from apps.households.services import add_member
from conftest import login, make_user

pytestmark = pytest.mark.django_db


def url(household, suffix=""):
    return f"/api/v1/households/{household.id}{suffix}"


def role_id(household, code):
    with household_context(household.id):
        return str(Role.objects.get(code=code).id)


def test_admin_changes_member_role(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="viewer")
    login(api, alice)
    response = api.patch(
        url(alice_household, f"/members/{member.id}"),
        {"role_id": role_id(alice_household, "member")},
    )
    assert response.status_code == 200
    assert response.data["role"]["code"] == "member"
    assert "expense.add" in response.data["effective_permissions"]


def test_last_admin_cannot_be_demoted_removed_or_leave(api, alice, alice_household):
    login(api, alice)
    me = api.get(url(alice_household)).data["my_member_id"]
    demote = api.patch(
        url(alice_household, f"/members/{me}"), {"role_id": role_id(alice_household, "viewer")}
    )
    assert demote.status_code == 422
    assert demote.data["error"]["code"] == "last_admin"
    assert api.delete(url(alice_household, f"/members/{me}")).data["error"]["code"] == "last_admin"
    assert api.post(url(alice_household, "/leave")).data["error"]["code"] == "last_admin"


def test_admin_can_step_down_once_another_admin_exists(api, alice, bob, alice_household):
    add_member(household=alice_household, user=bob, role_code="admin")
    login(api, alice)
    me = api.get(url(alice_household)).data["my_member_id"]
    response = api.patch(
        url(alice_household, f"/members/{me}"), {"role_id": role_id(alice_household, "viewer")}
    )
    assert response.status_code == 200


def test_member_can_leave(api, alice, bob, alice_household):
    add_member(household=alice_household, user=bob, role_code="member")
    login(api, bob)
    assert api.post(url(alice_household, "/leave")).status_code == 204
    assert api.get(url(alice_household)).status_code == 404


def test_removed_member_history_kept_as_former_member(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="member")
    login(api, alice)
    assert api.delete(url(alice_household, f"/members/{member.id}")).status_code == 204
    active = api.get(url(alice_household, "/members")).data["results"]
    everyone = api.get(url(alice_household, "/members?status=all")).data["results"]
    assert [m["email"] for m in active] == ["alice@example.com"]
    assert {m["email"]: m["status"] for m in everyone}["bob@example.com"] == "REMOVED"


def test_tc_perm_05_revoked_permission_applies_on_next_request(api, alice, bob, alice_household):
    """Admin turns off a switch; the member's very next request is refused."""
    member = add_member(household=alice_household, user=bob, role_code="member")
    login(api, bob)
    assert api.get(url(alice_household, "/members")).status_code == 200

    login(api, alice)
    response = api.put(
        url(alice_household, f"/members/{member.id}/permissions"),
        {"overrides": {"member.view": False, "household.manage": True}},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["overrides"] == {"member.view": False, "household.manage": True}
    assert "member.view" not in response.data["effective_permissions"]

    login(api, bob)  # no new login needed in real life; same token works
    assert api.get(url(alice_household, "/members")).status_code == 403
    assert api.patch(url(alice_household), {"name": "Renamed"}).status_code == 200


def test_admin_cannot_get_overrides(api, alice, alice_household):
    login(api, alice)
    me = api.get(url(alice_household)).data["my_member_id"]
    response = api.put(
        url(alice_household, f"/members/{me}/permissions"),
        {"overrides": {"member.view": False}},
        format="json",
    )
    assert response.data["error"]["code"] == "admin_has_all_permissions"


@pytest.mark.parametrize(
    "method,suffix,body",
    [
        ("patch", "/members/{other}", {"role_id": "{viewer}"}),
        ("delete", "/members/{other}", None),
        ("put", "/members/{other}/permissions", {"overrides": {}}),
        ("post", "/roles", {"name": "Helper", "permissions": []}),
        ("post", "/people", {"name": "Kamla"}),
        ("patch", "/settings", {"reminder_days_before": 5}),
        ("get", "/audit-logs", None),
        ("get", "/invitations", None),
    ],
)
def test_family_member_cannot_do_admin_things(
    api, alice, bob, alice_household, method, suffix, body
):
    """TC-PERM: management endpoints are refused (403) for a Family Member."""
    other = add_member(
        household=alice_household, user=make_user("c@example.com"), role_code="viewer"
    )
    add_member(household=alice_household, user=bob, role_code="member")
    path = suffix.format(other=other.id)
    if body and "role_id" in body:
        body = {"role_id": role_id(alice_household, "viewer")}
    login(api, bob)
    response = getattr(api, method)(url(alice_household, path), body, format="json")
    assert response.status_code == 403, (path, response.data)


def test_member_detail_shows_switches(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="viewer")
    login(api, alice)
    data = api.get(url(alice_household, f"/members/{member.id}")).data
    assert data["role"]["code"] == "viewer"
    assert "expense.view" in data["role_permissions"]
    assert data["overrides"] == {}
