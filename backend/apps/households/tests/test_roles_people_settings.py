import pytest

from apps.core.tenancy import household_context
from apps.households.models import Role
from apps.households.services import add_member
from conftest import login

pytestmark = pytest.mark.django_db


def url(household, suffix=""):
    return f"/api/v1/households/{household.id}{suffix}"


def test_roles_listed_with_member_counts(api, alice, alice_household):
    login(api, alice)
    roles = {r["code"]: r for r in api.get(url(alice_household, "/roles")).data}
    assert set(roles) == {"admin", "member", "viewer"}
    assert roles["admin"]["member_count"] == 1
    assert roles["admin"]["editable"] is False


def test_create_custom_role_and_assign(api, alice, bob, alice_household):
    login(api, alice)
    created = api.post(
        url(alice_household, "/roles"),
        {"name": "Cook", "permissions": ["expense.add", "expense.view"]},
        format="json",
    )
    assert created.status_code == 201, created.data
    assert created.data["code"] == "cook"
    assert created.data["permissions"] == ["expense.add", "expense.view"]
    member = add_member(household=alice_household, user=bob, role_code="viewer")
    changed = api.patch(
        url(alice_household, f"/members/{member.id}"), {"role_id": created.data["id"]}
    )
    assert changed.data["effective_permissions"] == ["expense.add", "expense.view"]


def test_admin_role_cannot_be_edited(api, alice, alice_household):
    login(api, alice)
    with household_context(alice_household.id):
        admin_id = Role.objects.get(code="admin").id
    response = api.patch(
        url(alice_household, f"/roles/{admin_id}"), {"permissions": []}, format="json"
    )
    assert response.data["error"]["code"] == "admin_role_locked"


def test_edit_viewer_role_permissions(api, alice, alice_household):
    login(api, alice)
    with household_context(alice_household.id):
        viewer_id = Role.objects.get(code="viewer").id
    response = api.patch(
        url(alice_household, f"/roles/{viewer_id}"),
        {"permissions": ["dashboard.view"]},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["permissions"] == ["dashboard.view"]


def test_unknown_permission_rejected(api, alice, alice_household):
    login(api, alice)
    response = api.post(
        url(alice_household, "/roles"),
        {"name": "X", "permissions": ["rocket.launch"]},
        format="json",
    )
    assert response.status_code == 400


def test_permission_catalog(api, alice):
    login(api, alice)
    codes = [p["code"] for p in api.get("/api/v1/permissions").data]
    assert "expense.add" in codes and "member.invite" in codes


def test_family_people_crud(api, alice, bob, alice_household):
    member = add_member(household=alice_household, user=bob, role_code="member")
    login(api, alice)
    created = api.post(
        url(alice_household, "/people"),
        {"name": "Kamla", "relationship": "Grandmother", "city": "Jaipur"},
    )
    assert created.status_code == 201, created.data
    linked = api.post(
        url(alice_household, "/people"),
        {"name": "Bob", "relationship": "Brother", "member_id": str(member.id)},
    )
    assert linked.data["member_name"] == "Bob Verma"
    dup = api.post(url(alice_household, "/people"), {"name": "kamla"})
    assert dup.status_code == 400
    updated = api.patch(
        url(alice_household, f"/people/{created.data['id']}"), {"city": "Pune", "is_active": False}
    )
    assert updated.data["city"] == "Pune" and updated.data["is_active"] is False
    login(api, bob)  # members can see the list but not change it
    assert len(api.get(url(alice_household, "/people")).data) == 2
    assert (
        api.patch(url(alice_household, f"/people/{created.data['id']}"), {"city": "X"}).status_code
        == 403
    )


def test_person_cannot_link_member_of_other_household(
    api, alice, bob, alice_household, bob_household
):
    with household_context(bob_household.id):
        from apps.households.models import HouseholdMember

        bob_member = HouseholdMember.objects.get().id
    login(api, alice)
    response = api.post(
        url(alice_household, "/people"), {"name": "Spy", "member_id": str(bob_member)}
    )
    assert response.status_code == 400


def test_household_settings(api, alice, alice_household):
    login(api, alice)
    data = api.get(url(alice_household, "/settings")).data
    assert data == {
        "budget_thresholds": [80, 100],
        "reminder_days_before": 3,
        "email_amounts_enabled": False,  # design 2.15: no amounts in emails by default
    }
    response = api.patch(
        url(alice_household, "/settings"),
        {"budget_thresholds": [100, 75], "reminder_days_before": 5},
        format="json",
    )
    assert response.data["budget_thresholds"] == [75, 100]
    bad = api.patch(url(alice_household, "/settings"), {"reminder_days_before": 99}, format="json")
    assert bad.status_code == 400
