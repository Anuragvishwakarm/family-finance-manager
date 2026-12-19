"""Plans, limits, the Super Admin console and support access (design 2.16, 2.17, C1, part 12)."""

from datetime import timedelta

import pyotp
import pytest
from django.utils import timezone

from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.ledger.serializers import household_today
from apps.platform.models import SupportAccessGrant
from apps.subscriptions import entitlements
from apps.subscriptions.models import PlanFeature, Subscription
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


@pytest.fixture(autouse=True)
def plans(db):
    """The migration's plans (a transactional test elsewhere may have flushed them)."""
    from apps.subscriptions.features import PREMIUM
    from apps.subscriptions.models import Plan

    entitlements.default_plan()
    premium, _ = Plan.objects.update_or_create(
        code="premium",
        defaults={
            "name": "Premium",
            "is_public": True,
            "sort_order": 2,
            "price_monthly": "99.00",
            "price_yearly": "999.00",
        },
    )
    for code, (on, value) in PREMIUM.items():
        PlanFeature.objects.get_or_create(
            plan=premium, code=code, defaults={"enabled": on, "limit": value}
        )


def set_limit(code, value, plan="free"):
    PlanFeature.objects.filter(plan__code=plan, code=code).update(limit=value)


def add_loan(api, h, lender="SBI"):
    today = household_today(h)
    return api.post(
        f"{base(h)}/loans",
        {
            "loan_type": "PERSONAL",
            "lender_name": lender,
            "principal_amount": "100000",
            "annual_rate": "12",
            "tenure_months": 12,
            "first_emi_date": str(today + timedelta(days=20)),
            "disbursement_date": str(today),
        },
        format="json",
    )


# ---- plans and limits ---------------------------------------------------------------


@db
def test_every_household_is_on_free_with_usage(api, alice, alice_household):
    login(api, alice)
    r = api.get(f"{base(alice_household)}/subscription")
    assert r.status_code == 200
    assert r.data["plan"]["code"] == "free" and r.data["status"] == "ACTIVE"
    members = next(f for f in r.data["features"] if f["code"] == "members.max")
    assert members["limit"] == 5 and members["used"] == 1
    sms = next(f for f in r.data["features"] if f["code"] == "notifications.sms_whatsapp")
    assert sms["enabled"] is False
    plans = api.get("/api/v1/plans").data
    assert [p["code"] for p in plans] == ["free", "premium"]  # Premium is on sale


@db
def test_limits_block_new_items_and_downgrade_keeps_data(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    set_limit("loans.max_active", 1)
    assert add_loan(api, h).status_code == 201
    r = add_loan(api, h, "HDFC")
    assert r.status_code == 422 and r.data["error"]["code"] == "plan_limit"
    assert "1 active loans" in r.data["error"]["message"]

    set_limit("exports.monthly", 1)
    body = {"report_type": "monthly", "format": "CSV", "from": "2026-11-01", "to": "2026-11-30"}
    assert api.post(f"{base(h)}/exports", body, format="json").status_code == 201
    assert api.post(f"{base(h)}/exports", body, format="json").status_code == 422

    # Premium, then it ends: the household is moved to Free and keeps its data.
    set_limit("loans.max_active", None, "premium")
    with household_context(h.id):
        from apps.subscriptions.models import Plan

        entitlements.start(
            h, Plan.objects.get(code="premium"), period_end=household_today(h) + timedelta(days=30)
        )
    assert add_loan(api, h, "HDFC").status_code == 201
    with household_context(h.id):
        Subscription.objects.filter(household=h, is_current=True).update(
            current_period_end=household_today(h) - timedelta(days=1)
        )
    r = api.get(f"{base(h)}/subscription")
    assert r.data["plan"]["code"] == "free"
    loans = next(f for f in r.data["features"] if f["code"] == "loans.max_active")
    assert loans["used"] == 2 and loans["limit"] == 1  # nothing deleted
    assert len(api.get(f"{base(h)}/loans").data) == 2
    assert add_loan(api, h, "ICICI").status_code == 422
    with household_context(h.id):
        assert Subscription.objects.filter(household=h, status="EXPIRED").count() == 1


@db
def test_one_household_as_admin_on_free(api, alice, alice_household):
    login(api, alice)
    r = api.post("/api/v1/households", {"name": "Second home"}, format="json")
    assert r.status_code == 422 and r.data["error"]["code"] == "plan_limit"


# ---- Super Admin console ------------------------------------------------------------


@pytest.fixture
def root():
    return make_user("root@example.com", is_platform_admin=True)


def admin_session(api, user):
    """Log in, set up two-factor, and return the console token."""
    login(api, user)
    setup = api.post("/api/v1/admin/2fa")
    assert setup.status_code == 200 and "<svg" in setup.data["qr_svg"]
    code = pyotp.TOTP(setup.data["secret"]).now()
    r = api.post("/api/v1/admin/2fa/verify", {"code": code}, format="json")
    assert r.status_code == 200, r.data
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return r.data["access"]


@db
def test_console_needs_platform_flag_and_two_factor(api, alice, alice_household, root):
    login(api, alice)
    assert api.get("/api/v1/admin/metrics").status_code == 403
    login(api, root)
    assert api.get("/api/v1/admin/metrics").status_code == 403  # no 2FA yet
    assert api.get("/api/v1/admin/2fa").data == {"enabled": False}
    bad = api.post("/api/v1/admin/2fa/verify", {"code": "000000"}, format="json")
    assert bad.status_code == 422
    admin_session(api, root)
    assert api.post("/api/v1/admin/2fa").status_code == 422  # already set up

    m = api.get("/api/v1/admin/metrics").data
    assert m["households"] >= 1 and m["households_by_plan"]["Free"] >= 1
    assert len(m["trend"]) == 12 and m["trend"][-1]["households"] >= 1
    assert m["trend"][-1]["users"] >= 1 and m["households_new_30d"] >= 1
    assert m["upgrades_pending"] == 0 and m["upgrades_approved_30d"] == 0
    assert {"month", "users", "households", "entries"} == set(m["trend"][0])
    rows = api.get("/api/v1/admin/households").data
    row = next(r for r in rows if r["id"] == alice_household.id)
    assert row["name"] == alice_household.name and row["members"] == 1
    assert row["plan_code"] == "free"
    # Metadata only: no amounts or descriptions anywhere.
    assert not {"amount", "income", "expense", "description"} & set(row)
    users = api.get("/api/v1/admin/users?q=alice").data
    assert users[0]["email"] == alice.email and users[0]["admin_of"] == 1


@db
def test_support_access_read_only_audited_and_revocable(api, alice, alice_household, root):
    h = alice_household
    token = admin_session(api, root)
    assert api.get(f"{base(h)}/expenses").status_code == 404  # no grant: nothing at all
    r = api.post(
        f"/api/v1/admin/households/{h.id}/support-access", {"reason": "short"}, format="json"
    )
    assert r.status_code == 400
    r = api.post(
        f"/api/v1/admin/households/{h.id}/support-access",
        {"reason": "Family says the dashboard totals look wrong"},
        format="json",
    )
    assert r.status_code == 201 and r.data["status"] == "REQUESTED"
    grant_id = r.data["id"]
    assert api.get(f"{base(h)}/expenses").status_code == 404  # still waiting

    # The household Admin sees the request (and a bell alert) and approves it.
    login(api, alice)
    assert api.get(f"{base(h)}/notifications").data["unread"] == 1
    listed = api.get(f"{base(h)}/support-access").data
    assert listed[0]["id"] == grant_id and listed[0]["requested_by"] == root.full_name
    too_long = api.post(
        f"{base(h)}/support-access/{grant_id}/approve", {"hours": 100}, format="json"
    )
    assert too_long.status_code == 422
    ok = api.post(f"{base(h)}/support-access/{grant_id}/approve", {"hours": 2}, format="json")
    assert ok.status_code == 200 and ok.data["status"] == "ACTIVE"

    # Support can read, never write.
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    detail = api.get(f"{base(h)}")
    assert detail.status_code == 200 and detail.data["my_role"]["code"] == "support"
    assert detail.data["support_until"] and "expense.add" not in detail.data["my_permissions"]
    assert api.get(f"{base(h)}/expenses").status_code == 200
    assert api.get(f"{base(h)}/dashboard/summary").status_code == 200
    w = api.post(f"{base(h)}/expenses", {"amount": "10"}, format="json")
    assert w.status_code == 403 and w.data["error"]["code"] == "support_read_only"
    # A normal (non-2FA) token of the same Super Admin is not enough.
    login(api, root)
    assert api.get(f"{base(h)}/expenses").status_code == 404

    # Every view is in the household's own activity log.
    login(api, alice)
    log = api.get(f"{base(h)}/audit-logs").data
    actions = [e["action"] for e in log["results"]]
    assert "support.viewed" in actions and "support.requested" in actions
    assert "support.approved" in actions

    # Revoked: access ends at once.
    assert api.post(f"{base(h)}/support-access/{grant_id}/revoke").data["status"] == "REVOKED"
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api.get(f"{base(h)}/expenses").status_code == 404

    # A second request, approved, then simply expires.
    r = api.post(
        f"/api/v1/admin/households/{h.id}/support-access",
        {"reason": "Checking the loan schedule once more"},
        format="json",
    )
    login(api, alice)
    api.post(f"{base(h)}/support-access/{r.data['id']}/approve", {"hours": 1}, format="json")
    with household_context(h.id):
        SupportAccessGrant.objects.filter(pk=r.data["id"]).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api.get(f"{base(h)}/expenses").status_code == 404
    status = api.get(f"/api/v1/admin/households/{h.id}/support-access").data[0]["status"]
    assert status == "EXPIRED"


@db
def test_members_cannot_approve_and_bob_cannot_see(api, alice, alice_household, bob, root):
    h = alice_household
    admin_session(api, root)
    r = api.post(
        f"/api/v1/admin/households/{h.id}/support-access",
        {"reason": "Family says the dashboard totals look wrong"},
        format="json",
    )
    member = make_user("member@example.com")
    add_member(household=h, user=member, role_code="member", added_by=alice)
    login(api, member)
    assert api.get(f"{base(h)}/support-access").status_code == 403
    assert api.post(f"{base(h)}/support-access/{r.data['id']}/approve").status_code == 403
    login(api, bob)
    assert api.post(f"{base(h)}/support-access/{r.data['id']}/approve").status_code == 404


@db
def test_suspend_household_and_user(api, alice, alice_household, bob, root):
    h = alice_household
    admin_session(api, root)
    url = f"/api/v1/admin/households/{h.id}"
    assert api.post(f"{url}/suspend", {}, format="json").status_code == 400  # reason needed
    assert api.post(f"{url}/suspend", {"reason": "Spam reports"}, format="json").status_code == 200
    console = api._credentials
    login(api, alice)
    r = api.post(f"{base(h)}/people", {"name": "Dadi"}, format="json")
    assert r.status_code == 403 and r.data["error"]["code"] == "household_suspended"
    assert api.get(f"{base(h)}/expenses").status_code == 200  # still readable
    log = [e["action"] for e in api.get(f"{base(h)}/audit-logs").data["results"]]
    assert "household.suspended" in log
    api.credentials(**console)
    assert api.post(f"{url}/reactivate", {"reason": "Checked"}, format="json").status_code == 200

    r = api.post(f"/api/v1/admin/users/{bob.pk}/suspend", {"reason": "Abuse"}, format="json")
    assert r.status_code == 200
    login(api, bob)
    assert api.get("/api/v1/me").status_code == 401
    api.credentials(**console)
    assert api.post(f"/api/v1/admin/users/{root.pk}/suspend", {"reason": "x"}).status_code == 422
    audit = api.get("/api/v1/admin/audit-logs").data["results"]
    assert {"user.suspended", "household.suspended", "admin.signed_in"} <= {
        a["action"] for a in audit
    }


@db
def test_plan_editing(api, root, alice, alice_household):
    admin_session(api, root)
    plans = api.get("/api/v1/admin/plans").data
    free = next(p for p in plans if p["code"] == "free")
    r = api.patch(
        f"/api/v1/admin/plans/{free['id']}",
        {"features": [{"code": "members.max", "enabled": True, "limit": 8}]},
        format="json",
    )
    assert r.status_code == 200
    assert next(f for f in r.data["features"] if f["code"] == "members.max")["limit"] == 8
    bad = api.patch(f"/api/v1/admin/plans/{free['id']}", {"is_public": False}, format="json")
    assert bad.status_code == 400
    premium = next(p for p in plans if p["code"] == "premium")
    r = api.patch(
        f"/api/v1/admin/households/{alice_household.id}/subscription",
        {"plan_code": premium["code"]},
        format="json",
    )
    assert r.status_code == 400  # a paid plan needs an end date
    end = str(household_today(alice_household) + timedelta(days=365))
    r = api.patch(
        f"/api/v1/admin/households/{alice_household.id}/subscription",
        {"plan_code": "premium", "current_period_end": end, "note": "Pilot family"},
        format="json",
    )
    assert r.status_code == 200
    login(api, alice)
    sub = api.get(f"{base(alice_household)}/subscription").data
    assert sub["plan"]["code"] == "premium"
    assert api.get("/api/v1/admin/plans").status_code == 403
