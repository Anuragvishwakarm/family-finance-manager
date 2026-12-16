import pytest

from apps.core.tenancy import household_context
from apps.households.catalog import ALL_CODES
from apps.households.models import HouseholdMember, HouseholdSettings, Role
from apps.households.services import add_member
from conftest import login, make_user

pytestmark = pytest.mark.django_db


def url(household, suffix=""):
    return f"/api/v1/households/{household.id}{suffix}"


def test_create_household_makes_creator_admin(api, alice):
    login(api, alice)
    response = api.post("/api/v1/households", {"name": "Sharma Family"})
    assert response.status_code == 201, response.data
    data = response.data
    assert data["name"] == "Sharma Family"
    assert data["currency"] == "INR"
    assert data["timezone"] == "Asia/Kolkata"
    assert data["fy_start_month"] == 4  # Indian financial year starts in April
    assert data["my_role"]["code"] == "admin"
    assert set(data["my_permissions"]) == set(ALL_CODES)

    with household_context(data["id"]):
        assert set(Role.objects.values_list("code", flat=True)) == {"admin", "member", "viewer"}
        assert HouseholdSettings.objects.count() == 1
        member = HouseholdMember.objects.get()
        assert member.user_id == alice.id


def test_create_household_validates_input(api, alice):
    login(api, alice)
    response = api.post(
        "/api/v1/households", {"name": "X", "timezone": "Mars/Base", "fy_start_month": 13}
    )
    assert response.status_code == 400
    assert {"timezone", "fy_start_month"} <= set(response.data["error"]["fields"])


def test_my_households_lists_only_mine(api, alice, alice_household, bob_household):
    login(api, alice)
    for path in ("/api/v1/households", "/api/v1/me/households"):
        response = api.get(path)
        assert response.status_code == 200
        assert [h["id"] for h in response.data] == [str(alice_household.id)]


def test_user_can_belong_to_two_households(api, alice, bob, alice_household, bob_household):
    add_member(household=bob_household, user=alice, role_code="viewer", added_by=bob)
    login(api, alice)
    names = sorted(h["name"] for h in api.get("/api/v1/me/households").data)
    assert names == ["Sharma Family", "Verma Family"]


def test_admin_can_update_settings(api, alice, alice_household):
    login(api, alice)
    response = api.patch(url(alice_household), {"name": "Sharma Parivar", "fy_start_month": 1})
    assert response.status_code == 200
    assert response.data["name"] == "Sharma Parivar"
    assert response.data["fy_start_month"] == 1


@pytest.mark.parametrize("role_code", ["member", "viewer"])
def test_non_admin_can_view_but_not_manage(api, alice, alice_household, role_code):
    other = make_user(f"{role_code}@example.com")
    add_member(household=alice_household, user=other, role_code=role_code, added_by=alice)
    login(api, other)
    assert api.get(url(alice_household)).status_code == 200
    response = api.patch(url(alice_household), {"name": "Hacked"})
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


def test_member_list(api, alice, bob, alice_household):
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, alice)
    response = api.get(url(alice_household, "/members"))
    assert response.status_code == 200
    emails = [m["email"] for m in response.data["results"]]
    assert emails == ["alice@example.com", "bob@example.com"]


def test_suspended_household_is_read_only(api, alice, alice_household):
    with household_context(alice_household.id):
        alice_household.status = "SUSPENDED"
        alice_household.save(update_fields=["status"])
    login(api, alice)
    assert api.get(url(alice_household)).status_code == 200
    response = api.patch(url(alice_household), {"name": "New name"})
    assert response.status_code == 403
    assert response.data["error"]["code"] == "household_suspended"


def test_permission_override_takes_effect_on_next_request(api, alice, bob, alice_household):
    from apps.households.models import MemberPermissionOverride, Permission

    member = add_member(household=alice_household, user=bob, role_code="viewer", added_by=alice)
    login(api, bob)
    assert api.patch(url(alice_household), {"name": "Renamed"}).status_code == 403
    with household_context(alice_household.id):
        MemberPermissionOverride.objects.create(
            member=member, permission=Permission.objects.get(code="household.manage"), allowed=True
        )
    assert api.patch(url(alice_household), {"name": "Renamed"}).status_code == 200
