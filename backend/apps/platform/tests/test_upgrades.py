"""Free -> Premium: the Admin asks, pays, the Super Admin approves (design 12.3, 12.4)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.test import override_settings

from apps.households.services import add_member
from apps.ledger.serializers import household_today
from apps.platform.tests.test_platform import admin_session, plans, root  # noqa: F401
from apps.subscriptions.upgrades import add_months
from conftest import login, make_user

db = pytest.mark.django_db
URL = "subscription/upgrade-requests"


def base(h):
    return f"/api/v1/households/{h.id}"


def ask(api, h, period="YEARLY", expect=201, plan="premium"):
    r = api.post(
        f"{base(h)}/{URL}",
        {"plan_code": plan, "billing_period": period, "contact_phone": "+91 98765 43210"},
        format="json",
    )
    assert r.status_code == expect, r.data
    return r.data


@db
@override_settings(PAYMENT_UPI_ID="familyfinance@upi")
def test_request_approve_and_renew(api, alice, alice_household, root):  # noqa: F811
    h = alice_household
    login(api, alice)
    plans_offered = api.get("/api/v1/plans").data
    premium = next(p for p in plans_offered if p["code"] == "premium")
    assert str(premium["price_yearly"]) == "999.00"

    req = ask(api, h)
    assert req["status"] == "PENDING" and req["amount"] == "999.00"
    assert any("Upgrade request" in m.subject for m in mail.outbox)
    listing = api.get(f"{base(h)}/{URL}").data
    assert listing["how_to_pay"]["upi_id"] == "familyfinance@upi"
    assert ask(api, h, "MONTHLY", expect=422)["error"]["code"] == "already_pending"
    assert ask(api, h, plan="free", expect=422)["error"]["code"] == "plan_not_for_sale"

    # Super Admin sees it (no money of the family, only the request) and approves.
    console = admin_session(api, root)
    rows = api.get("/api/v1/admin/upgrade-requests").data
    row = next(r for r in rows if str(r["id"]) == req["id"])
    assert row["household_name"] == "Sharma Family" and row["plan_code"] == "premium"
    ok = api.post(
        f"/api/v1/admin/households/{h.id}/upgrade-requests/{req['id']}/approve",
        {"payment_reference": "UTR123456"},
        format="json",
    )
    assert ok.status_code == 200, ok.data
    today = household_today(h)
    assert ok.data["period_end"] == add_months(today, 12)
    again = api.post(f"/api/v1/admin/households/{h.id}/upgrade-requests/{req['id']}/approve")
    assert again.status_code == 422

    login(api, alice)
    sub = api.get(f"{base(h)}/subscription").data
    assert sub["plan"]["code"] == "premium"
    assert sub["current_period_end"] == add_months(today, 12)
    bell = api.get(f"{base(h)}/notifications").data["results"]
    assert any("Premium is on until" in n["title"] for n in bell)

    # Renewing early adds a month to the current end.
    renew = ask(api, h, "MONTHLY")
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {console}")
    api.post(f"/api/v1/admin/households/{h.id}/upgrade-requests/{renew['id']}/approve")
    login(api, alice)
    sub = api.get(f"{base(h)}/subscription").data
    assert sub["current_period_end"] == add_months(add_months(today, 12), 1)


@db
def test_decline_cancel_and_permissions(api, alice, alice_household, root):  # noqa: F811
    h = alice_household
    member = make_user("member@example.com")
    add_member(household=h, user=member, role_code="member")
    login(api, member)
    assert api.get(f"{base(h)}/{URL}").status_code == 200
    ask(api, h, expect=403)

    login(api, alice)
    req = ask(api, h, "MONTHLY")
    assert req["amount"] == "99.00"
    assert api.post(f"{base(h)}/{URL}/{req['id']}/cancel").data["status"] == "CANCELLED"
    assert api.post(f"{base(h)}/{URL}/{req['id']}/cancel").status_code == 422

    req = ask(api, h)
    # Only the Super Admin (with two-factor) can decide.
    decide = f"/api/v1/admin/households/{h.id}/upgrade-requests/{req['id']}"
    assert api.post(f"{decide}/approve").status_code == 403
    admin_session(api, root)
    assert api.post(f"{decide}/decline", {}, format="json").status_code == 400
    r = api.post(f"{decide}/decline", {"note": "Payment not received yet"}, format="json")
    assert r.data["status"] == "DECLINED"
    assert api.get("/api/v1/admin/upgrade-requests").data == []
    assert len(api.get("/api/v1/admin/upgrade-requests?status=ALL").data) == 2

    login(api, alice)
    assert api.get(f"{base(h)}/subscription").data["plan"]["code"] == "free"
    latest = api.get(f"{base(h)}/{URL}").data["requests"][0]
    assert latest["status"] == "DECLINED" and latest["admin_note"] == "Payment not received yet"


@db
def test_other_households_cannot_see_requests(api, alice, bob, alice_household, bob_household):
    login(api, alice)
    req = ask(api, alice_household)
    login(api, bob)
    assert api.get(f"{base(alice_household)}/{URL}").status_code == 404
    url = f"{base(bob_household)}/{URL}/{req['id']}/cancel"
    assert api.post(url).status_code == 404


def test_add_months_keeps_month_end():
    from datetime import date

    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2026, 12, 18), 12) == date(2027, 12, 18)
    assert add_months(date(2026, 12, 18), 1) - date(2026, 12, 18) == timedelta(days=31)
