import pytest

from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.notifications.models import Notification
from apps.notifications.services import notify_members_with
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


@db
def test_each_person_sees_and_marks_only_their_own(api, alice, alice_household):
    bob = make_user("bob2@example.com")
    add_member(household=alice_household, user=bob, role_code="viewer", added_by=alice)
    with household_context(alice_household.id, user_id=alice.pk):
        n = notify_members_with(
            household=alice_household,
            permission="budget.view",
            type="t",
            title="Hello",
            dedupe_key="k1",
        )
        notify_members_with(
            household=alice_household,
            permission="budget.view",
            type="t",
            title="Hello",
            dedupe_key="k1",
        )
        assert n == 2
        # RLS: Alice's session cannot even read Bob's row.
        assert Notification.objects.count() == 1
    login(api, bob)
    data = api.get(f"{base(alice_household)}/notifications").data
    assert data["unread"] == 1 and data["results"][0]["title"] == "Hello"
    login(api, alice)
    assert api.post(f"{base(alice_household)}/notifications/read-all").data == {"updated": 1}
    assert api.get(f"{base(alice_household)}/notifications").data["unread"] == 0
    login(api, bob)
    assert api.get(f"{base(alice_household)}/notifications").data["unread"] == 1


@db
def test_only_members_with_the_permission_are_told(api, alice, alice_household):
    viewer = make_user("v2@example.com")
    add_member(household=alice_household, user=viewer, role_code="viewer", added_by=alice)
    with household_context(alice_household.id, user_id=alice.pk):
        assert (
            notify_members_with(
                household=alice_household,
                permission="budget.manage",
                type="t",
                title="x",
                dedupe_key="k2",
            )
            == 1
        )
