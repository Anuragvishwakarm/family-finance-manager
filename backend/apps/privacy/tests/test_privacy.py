"""Phase 14: DPDP Act 2023 checklist (design 11.8, M11) and account-status security."""

import io
import json
import zipfile
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.tenancy import household_context
from apps.households.models import Household, HouseholdMember
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.privacy import services
from conftest import PASSWORD, login, make_user

db = pytest.mark.django_db
transactional = pytest.mark.django_db(transaction=True)


def url(h, suffix=""):
    return f"/api/v1/households/{h.id}{suffix}"


def add_expense(api, household, amount="250.00"):
    from apps.catalog.models import Category

    with household_context(household.id):
        cat = Category.objects.filter(kind="EXPENSE", parent__isnull=True).first()
    r = api.post(
        url(household, "/expenses"),
        {
            "amount": amount,
            "txn_date": timezone.localdate().isoformat(),
            "category_id": str(cat.id),
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    return r.data


@db
def test_sign_up_needs_consent_and_records_the_notice_version(api, settings):
    body = {"email": "neha@example.com", "password": "Saving-For-Goa-26", "full_name": "Neha"}
    r = api.post("/api/v1/auth/register", body, format="json")
    assert r.status_code == 400 and "accept_privacy" in r.data["error"]["fields"]
    r = api.post("/api/v1/auth/register", {**body, "accept_privacy": False}, format="json")
    assert r.status_code == 400
    r = api.post("/api/v1/auth/register", {**body, "accept_privacy": True}, format="json")
    assert r.status_code == 201
    user = User.objects.get(email="neha@example.com")
    assert user.privacy_accepted_at and user.privacy_version == settings.PRIVACY_NOTICE_VERSION


@db
def test_legal_page_names_a_grievance_officer(api):
    r = api.get("/api/v1/legal")
    assert r.status_code == 200
    assert r.data["grievance_officer"]["email"]
    assert r.data["deletion_grace_days"] == 30 and r.data["data_location"] == "India"


@db
def test_admin_downloads_everything_as_json_and_csv(api, alice, bob, alice_household):
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, alice)
    add_expense(api, alice_household, "1234.50")
    r = api.get(url(alice_household, "/data-export"))
    assert r.status_code == 200 and r["Content-Type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert {"README.txt", "household.json", "csv/transactions.csv"} <= set(names)
    data = json.loads(z.read("household.json"))["tables"]
    assert data["households"][0]["name"] == "Sharma Family"
    assert [t["amount"] for t in data["transactions"]] == ["1234.50"]
    assert {p["email"] for p in data["people_with_logins"]} == {
        "alice@example.com",
        "bob@example.com",
    }
    # No secrets in the export (password hashes, invitation tokens, 2FA secrets).
    raw = z.read("household.json").decode()
    assert "argon2" not in raw and "pbkdf2" not in raw and "token_hash" not in raw
    # Only Admins (household.manage) can export.
    login(api, bob)
    assert api.get(url(alice_household, "/data-export")).status_code == 403
    with household_context(alice_household.id):
        assert AuditLog.objects.filter(action="household.data_exported").count() == 1


@db
def test_household_deletion_grace_cancel_and_erase(api, alice, bob, alice_household, bob_household):
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, alice)
    add_expense(api, alice_household)
    r = api.post(url(alice_household, "/delete-request"), {"confirm_name": "wrong"}, format="json")
    assert r.status_code == 400
    r = api.post(
        url(alice_household, "/delete-request"), {"confirm_name": "sharma family"}, format="json"
    )
    assert r.status_code == 200 and r.data["status"] == "DELETION_PENDING"
    assert r.data["deletion_scheduled_for"]
    # Read-only during the 30 days, but still readable, and cancellable.
    assert api.get(url(alice_household, "/expenses")).status_code == 200
    assert api.post(url(alice_household, "/expenses"), {}, format="json").status_code == 403
    login(api, bob)
    assert api.post(url(alice_household, "/delete-cancel")).status_code == 403
    login(api, alice)
    assert api.post(url(alice_household, "/delete-cancel")).data["status"] == "ACTIVE"
    api.post(
        url(alice_household, "/delete-request"), {"confirm_name": "Sharma Family"}, format="json"
    )

    # The nightly job does nothing before 30 days ...
    assert services.purge_due()["households"] == 0
    # ... and erases everything after them, except the audit trail.
    assert services.purge_due(timezone.now() + timedelta(days=31))["households"] == 1
    with household_context(alice_household.id):
        assert not Household.objects.filter(pk=alice_household.id).exists()
        assert Transaction.objects.count() == 0
        assert HouseholdMember.objects.count() == 0
        assert AuditLog.objects.filter(action="household.erased").exists()
    for model in services.household_models():
        with household_context(alice_household.id):
            assert model._base_manager.filter(household_id=alice_household.id).count() == 0
    # Bob's own household is untouched.
    with household_context(bob_household.id):
        assert Household.objects.filter(pk=bob_household.id).exists()
    login(api, alice)
    assert api.get(url(alice_household)).status_code == 404


@db
def test_account_deletion_rules_cancel_by_login_and_erase(
    api, alice, bob, alice_household, bob_household
):
    # Alice is the only Admin of a household with another member: must hand over first.
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, alice)
    r = api.post("/api/v1/me/delete-account", {"password": "nope"}, format="json")
    assert r.status_code == 400
    r = api.post("/api/v1/me/delete-account", {"password": PASSWORD}, format="json")
    assert r.status_code == 422 and r.data["error"]["code"] == "last_admin"

    # Bob is a member of Alice's household and the only person in his own.
    login(api, bob)
    r = api.post("/api/v1/me/delete-account", {"password": PASSWORD}, format="json")
    assert r.status_code == 200 and r.data["erase_on"]
    bob.refresh_from_db()
    assert bob.status == User.Status.DELETION_PENDING
    with household_context(bob_household.id):
        assert Household.objects.get().status == Household.Status.DELETION_PENDING
    # Logged out at once: the old access token no longer works.
    assert api.get("/api/v1/me").status_code == 401

    # Logging in again within 30 days cancels everything.
    api.credentials()
    r = api.post("/api/v1/auth/login", {"email": "bob@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.data["deletion_cancelled"] is True
    bob.refresh_from_db()
    assert bob.status == User.Status.ACTIVE
    with household_context(bob_household.id):
        assert Household.objects.get().status == Household.Status.ACTIVE

    # Ask again and let 30 days pass: personal details are gone, history keeps "Deleted user".
    login(api, bob)
    api.post("/api/v1/me/delete-account", {"password": PASSWORD}, format="json")
    result = services.purge_due(timezone.now() + timedelta(days=31))
    assert result == {"households": 1, "users": 1, "failed": 0}
    bob.refresh_from_db()
    assert bob.email.endswith("@deleted.invalid") and bob.full_name == "Deleted user"
    assert bob.status == User.Status.DELETED and not bob.has_usable_password()
    with household_context(alice_household.id):
        member = HouseholdMember.objects.get(user=bob)
        assert member.status == HouseholdMember.Status.REMOVED
    api.credentials()
    r = api.post("/api/v1/auth/login", {"email": "bob@example.com", "password": PASSWORD})
    assert r.status_code == 401


@db
def test_my_own_data_download(api, alice, alice_household):
    login(api, alice)
    r = api.get("/api/v1/me/data-export")
    assert r.status_code == 200
    assert r.data["account"]["email"] == "alice@example.com"
    assert [h["household_id"] for h in r.data["households"]] == [str(alice_household.id)]


@db
def test_suspended_user_is_locked_out_at_once(api, alice, alice_household):
    """Security finding F1: the 15-minute access token must stop working immediately."""
    login(api, alice)
    assert api.get("/api/v1/me").status_code == 200
    User.objects.filter(pk=alice.pk).update(status=User.Status.SUSPENDED)
    r = api.get("/api/v1/me")
    assert r.status_code == 401 and r.data["error"]["code"] == "account_inactive"


@db
def test_tc_sec_04_unknown_and_known_email_get_the_same_answer(api, alice):
    known = api.post("/api/v1/auth/password/forgot", {"email": "alice@example.com"}, format="json")
    unknown = api.post("/api/v1/auth/password/forgot", {"email": "zz@example.com"}, format="json")
    assert known.status_code == unknown.status_code and known.data == unknown.data


@db
def test_staff_account_cannot_self_delete(api):
    staff = make_user("staff@example.com", is_platform_admin=True)
    login(api, staff)
    r = api.post("/api/v1/me/delete-account", {"password": PASSWORD}, format="json")
    assert r.status_code == 422
