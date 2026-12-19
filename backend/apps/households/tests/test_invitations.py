import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.core.tenancy import household_context
from apps.households.models import HouseholdMember, Invitation, Role
from apps.households.services import add_member
from conftest import login, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def role_ids(alice_household):
    with household_context(alice_household.id):
        return {r.code: str(r.id) for r in Role.objects.all()}


def invite(api, household, email, role_id, capture):
    with capture(execute=True):
        response = api.post(
            f"/api/v1/households/{household.id}/invitations",
            {"email": email, "role_id": role_id},
        )
    token = None
    if mail.outbox:
        match = re.search(r"/invite/(\S+)", mail.outbox[-1].body)
        token = match.group(1) if match else None
    return response, token


def test_invite_accept_happy_path(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    response, token = invite(
        api,
        alice_household,
        "Sunita@Example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    assert response.status_code == 201, response.data
    assert response.data["email"] == "sunita@example.com"
    assert response.data["status"] == "PENDING"
    assert "Sharma Family" in mail.outbox[0].subject
    assert token and token.startswith(str(alice_household.id))

    # The link shows who invited whom, without logging in.
    api.credentials()
    preview = api.get(f"/api/v1/invitations/{token}")
    assert preview.status_code == 200
    assert preview.data["household_name"] == "Sharma Family"
    assert preview.data["invited_by_name"] == "Alice Sharma"
    assert preview.data["role_name"] == "Family Member"

    sunita = make_user("sunita@example.com")
    login(api, sunita)
    accepted = api.post(f"/api/v1/invitations/{token}/accept")
    assert accepted.status_code == 200, accepted.data
    assert accepted.data["my_role"]["code"] == "member"
    assert api.get(f"/api/v1/households/{alice_household.id}").status_code == 200

    again = api.post(f"/api/v1/invitations/{token}/accept")
    assert again.status_code == 422
    assert again.data["error"]["code"] == "invitation_used"


def test_wrong_email_cannot_accept(
    api, alice, bob, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    _, token = invite(
        api,
        alice_household,
        "sunita@example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    login(api, bob)
    response = api.post(f"/api/v1/invitations/{token}/accept")
    assert response.status_code == 422
    assert response.data["error"]["code"] == "invitation_email_mismatch"
    assert api.get(f"/api/v1/households/{alice_household.id}").status_code == 404


def test_unverified_user_cannot_accept(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    _, token = invite(
        api,
        alice_household,
        "new@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    login(api, make_user("new@example.com", verified=False))
    response = api.post(f"/api/v1/invitations/{token}/accept")
    assert response.status_code == 403
    assert response.data["error"]["code"] == "email_not_verified"


def test_expired_invitation(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    _, token = invite(
        api,
        alice_household,
        "late@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    with household_context(alice_household.id):
        Invitation.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    login(api, make_user("late@example.com"))
    response = api.post(f"/api/v1/invitations/{token}/accept")
    assert response.data["error"]["code"] == "invitation_expired"


def test_revoked_invitation(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    created, token = invite(
        api,
        alice_household,
        "gone@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    revoke = api.delete(f"/api/v1/households/{alice_household.id}/invitations/{created.data['id']}")
    assert revoke.status_code == 204
    login(api, make_user("gone@example.com"))
    response = api.post(f"/api/v1/invitations/{token}/accept")
    assert response.data["error"]["code"] == "invitation_revoked"


def test_resend_gives_new_link_and_old_one_stops_working(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    created, old_token = invite(
        api,
        alice_household,
        "ravi@example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    with django_capture_on_commit_callbacks(execute=True):
        resent = api.post(
            f"/api/v1/households/{alice_household.id}/invitations/{created.data['id']}/resend"
        )
    assert resent.status_code == 200
    new_token = re.search(r"/invite/(\S+)", mail.outbox[-1].body).group(1)
    assert new_token != old_token
    assert api.get(f"/api/v1/invitations/{old_token}").status_code == 404
    assert api.get(f"/api/v1/invitations/{new_token}").status_code == 200


def test_tampered_or_garbage_tokens_are_404(api, alice_household):
    for token in ["nonsense", f"{alice_household.id}.wrong-secret", "not-a-uuid.secret"]:
        assert api.get(f"/api/v1/invitations/{token}").status_code == 404


def test_member_limit_counts_pending_invitations(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks, settings
):
    from apps.subscriptions.models import PlanFeature

    # Limits are plan data (design 12.2): make the Free plan allow 3 places.
    PlanFeature.objects.filter(plan__code="free", code="members.max").update(limit=3)
    login(api, alice)
    add_member(household=alice_household, user=make_user("m1@example.com"), role_code="member")
    ok, _ = invite(
        api,
        alice_household,
        "p1@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    assert ok.status_code == 201  # 1 admin + 1 member + 1 pending = 3
    blocked, _ = invite(
        api,
        alice_household,
        "p2@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    assert blocked.status_code == 422
    assert blocked.data["error"]["code"] == "member_limit_reached"


def test_cannot_invite_existing_member_or_duplicate(
    api, alice, alice_household, role_ids, django_capture_on_commit_callbacks
):
    login(api, alice)
    me, _ = invite(
        api,
        alice_household,
        "alice@example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    assert me.data["error"]["code"] == "already_member"
    invite(
        api,
        alice_household,
        "x@example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    dup, _ = invite(
        api,
        alice_household,
        "X@example.com",
        role_ids["member"],
        django_capture_on_commit_callbacks,
    )
    assert dup.data["error"]["code"] == "already_invited"


def test_cannot_invite_with_role_from_another_household(api, alice, alice_household, bob_household):
    with household_context(bob_household.id):
        bob_role = str(Role.objects.get(code="viewer").id)
    login(api, alice)
    response = api.post(
        f"/api/v1/households/{alice_household.id}/invitations",
        {"email": "z@example.com", "role_id": bob_role},
    )
    assert response.status_code == 422
    assert response.data["error"]["code"] == "invalid_role"


def test_non_admin_cannot_invite(api, alice, bob, alice_household, role_ids):
    add_member(household=alice_household, user=bob, role_code="member")
    login(api, bob)
    response = api.post(
        f"/api/v1/households/{alice_household.id}/invitations",
        {"email": "z@example.com", "role_id": role_ids["viewer"]},
    )
    assert response.status_code == 403


def test_removed_member_can_rejoin_by_invitation(
    api, alice, bob, alice_household, role_ids, django_capture_on_commit_callbacks
):
    member = add_member(household=alice_household, user=bob, role_code="member")
    login(api, alice)
    assert (
        api.delete(f"/api/v1/households/{alice_household.id}/members/{member.id}").status_code
        == 204
    )
    _, token = invite(
        api,
        alice_household,
        "bob@example.com",
        role_ids["viewer"],
        django_capture_on_commit_callbacks,
    )
    login(api, bob)
    assert api.post(f"/api/v1/invitations/{token}/accept").status_code == 200
    with household_context(alice_household.id):
        member.refresh_from_db()
        assert member.status == HouseholdMember.Status.ACTIVE
        assert member.role.code == "viewer"
