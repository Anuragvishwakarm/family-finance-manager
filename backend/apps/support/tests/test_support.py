"""Family support (design 2.11, W10–W12, TC-FS-01 to 11)."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.ledger.serializers import household_today
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def person(api, h, name, relationship="SON", city=""):
    r = api.post(
        f"{base(h)}/support/contributors",
        {"name": name, "relationship": relationship, "city": city},
        format="json",
    )
    assert r.status_code == 201, r.data
    return r.data["id"]


@pytest.fixture
def family(api, alice, alice_household):
    login(api, alice)
    h = alice_household
    return {
        "h": h,
        "son": person(api, h, "Arjun", "SON", "Bengaluru"),
        "us": person(api, h, "Rahul", "OTHER", "Pune"),
        "mother": person(api, h, "Savitri", "MOTHER", "Varanasi"),
        "wife": person(api, h, "Sunita", "SPOUSE", "Pune"),
    }


def today(h, back=0):
    return household_today(h) - timedelta(days=back)


def send(api, f, sender, receiver, amount, direction="INBOUND", expect=201, **extra):
    body = {
        "direction": direction,
        "sender_id": f[sender],
        "receiver_id": f[receiver],
        "amount": amount,
        "transfer_date": str(extra.pop("on", today(f["h"], 3))),
        "method": "UPI",
        **extra,
    }
    r = api.post(f"{base(f['h'])}/support/transfers", body, format="json")
    assert r.status_code == expect, r.data
    return r.data


def receive(api, f, t, amount=None, back=1, expect=201):
    body = {"received_date": str(today(f["h"], back))}
    if amount:
        body["amount"] = amount
    r = api.post(f"{base(f['h'])}/support/transfers/{t['id']}/receipts", body, format="json")
    assert r.status_code == expect, r.data
    return r.data


def flows(h, flow):
    with household_context(h.id):
        return sorted(
            Transaction.objects.filter(flow_class=flow, is_void=False).values_list(
                "amount", flat=True
            )
        )


def summary(api, f, start=None, end=None):
    start = start or today(f["h"]).replace(day=1) - timedelta(days=40)
    end = end or today(f["h"])
    return api.get(f"{base(f['h'])}/support/summary?from={start}&to={end}").data


@db
def test_tc_fs_01_02_pending_inbound_counts_only_when_confirmed(api, family):
    f = family
    t = send(api, f, "son", "us", "15000", reference_id="upi123")
    assert t["status"] == "SENT" and t["pending"] == "15000.00"
    assert t["reference_id"] == "UPI123"
    assert flows(f["h"], "SUPPORT_IN") == []
    s = summary(api, f)
    assert (s["received"], s["pending_inbound"], s["pending_count"]) == ("0.00", "15000.00", 1)
    notes = api.get(f"{base(f['h'])}/notifications").data
    assert notes["unread"] == 1 and "on its way" in notes["results"][0]["title"]
    t = receive(api, f, t)
    assert t["status"] == "RECEIVED" and t["pending"] == "0.00"
    assert flows(f["h"], "SUPPORT_IN") == [D("15000")]
    with household_context(f["h"].id):
        row = Transaction.objects.get(flow_class="SUPPORT_IN")
        assert row.txn_date == today(f["h"], 1) and row.source_type == "SUPPORT_RECEIPT"
    s = summary(api, f)
    assert (s["received"], s["pending_inbound"]) == ("15000.00", "0.00")
    assert s["by_sender"][0]["name"] == "Arjun"
    # Money from family is not income, but it is in net savings.
    dash = api.get(f"{base(f['h'])}/dashboard/summary?from={today(f['h'], 30)}").data
    assert D(dash["income"]) == 0 and D(dash["support_in"]) == D("15000")
    assert D(dash["net_savings"]) == D("15000")
    # The "on its way" alert is settled once confirmed.
    assert api.get(f"{base(f['h'])}/notifications").data["unread"] == 0


@db
def test_tc_fs_03_04_05_partial_receipts_too_much_and_void(api, family):
    f = family
    t = send(api, f, "son", "us", "10000")
    t = receive(api, f, t, "6000", back=2)
    assert (t["status"], t["amount_received"], t["pending"]) == (
        "PARTIALLY_RECEIVED",
        "6000.00",
        "4000.00",
    )
    r = api.post(
        f"{base(f['h'])}/support/transfers/{t['id']}/receipts",
        {"received_date": str(today(f["h"])), "amount": "4500"},
        format="json",
    )
    assert r.status_code == 422 and r.data["error"]["code"] == "receipt_too_large"
    t = receive(api, f, t)  # the rest
    assert t["status"] == "RECEIVED" and flows(f["h"], "SUPPORT_IN") == [D("4000"), D("6000")]
    first = t["receipts"][0]["id"]
    r = api.post(f"{base(f['h'])}/support/transfers/{t['id']}/receipts/{first}/void")
    assert r.status_code == 200
    assert (r.data["status"], r.data["amount_received"]) == ("PARTIALLY_RECEIVED", "4000.00")
    assert flows(f["h"], "SUPPORT_IN") == [D("4000")]


@db
def test_tc_fs_06_07_outbound_is_cash_flow_not_expense(api, family):
    f = family
    t = send(api, f, "us", "mother", "8000", direction="OUTBOUND", purpose="MEDICAL")
    assert t["status"] == "SENT" and flows(f["h"], "SUPPORT_OUT") == [D("8000")]
    with household_context(f["h"].id):
        row = Transaction.objects.get(flow_class="SUPPORT_OUT")
        assert row.txn_date == today(f["h"], 3) and row.category_id is None
    dash = api.get(f"{base(f['h'])}/dashboard/summary?from={today(f['h'], 30)}").data
    assert D(dash["expense"]) == 0 and D(dash["support_out"]) == D("8000")
    assert D(dash["net_savings"]) == D("-8000")
    # Hearing that it arrived changes the status only.
    t = receive(api, f, t)
    assert t["status"] == "RECEIVED" and flows(f["h"], "SUPPORT_OUT") == [D("8000")]
    # Planned money: nothing until it is sent.
    plan = send(
        api, f, "us", "mother", "5000", direction="OUTBOUND", status="PENDING", on=today(f["h"], -5)
    )
    assert plan["status"] == "PENDING" and len(flows(f["h"], "SUPPORT_OUT")) == 1
    assert summary(api, f)["planned_outbound"] == "5000.00"
    r = api.post(
        f"{base(f['h'])}/support/transfers/{plan['id']}/mark-sent",
        {"sent_on": str(today(f["h"]))},
        format="json",
    )
    assert r.status_code == 200 and r.data["transfer_date"] == str(today(f["h"]))
    assert flows(f["h"], "SUPPORT_OUT") == [D("5000"), D("8000")]


@db
def test_tc_fs_08_internal_never_touches_the_ledger(api, family):
    f = family
    t = send(api, f, "us", "wife", "20000", direction="INTERNAL", method="BANK_TRANSFER")
    assert t["status"] == "RECEIVED"
    with household_context(f["h"].id):
        assert not Transaction.objects.filter(source_id=t["id"]).exists()
        assert not Transaction.objects.exists()
    s = summary(api, f)
    assert (s["internal"], s["received"], s["sent"]) == ("20000.00", "0.00", "0.00")


@db
def test_tc_fs_09_duplicate_reference(api, family):
    f = family
    t = send(api, f, "son", "us", "5000", reference_id="UTR998877")
    dup = send(api, f, "son", "us", "5000", reference_id=" utr998877 ", expect=409)
    assert dup["error"]["code"] == "duplicate_reference"
    # Same number on another method is a different payment.
    send(api, f, "son", "us", "5000", reference_id="UTR998877", method="NEFT")
    api.post(f"{base(f['h'])}/support/transfers/{t['id']}/cancel", {}, format="json")
    send(api, f, "son", "us", "5000", reference_id="UTR998877")


@db
def test_tc_fs_10_applicable_month_vs_cash_date(api, family):
    f = family
    t = send(
        api,
        f,
        "son",
        "us",
        "12000",
        on=date(2026, 3, 31),
        applicable_month="2026-04-15",
        received_on="2026-03-31",
    )
    assert t["applicable_month"] == "2026-04-01" and t["status"] == "RECEIVED"
    march = summary(api, f, date(2026, 3, 1), date(2026, 3, 31))
    april = summary(api, f, date(2026, 4, 1), date(2026, 4, 30))
    assert march["received"] == "12000.00" and april["received"] == "0.00"  # cash flow
    assert march["by_sender"] == [] and april["by_sender"][0]["amount"] == "12000.00"
    months = {m["month"]: m["received"] for m in april["months"]}
    assert months["2026-04-01"] == "12000.00" and months["2026-03-01"] == "0.00"
    assert len(april["months"]) == 12
    r = api.get(f"{base(f['h'])}/support/transfers?month=2026-04-01")
    assert [x["id"] for x in r.data] == [t["id"]]


@db
def test_tc_fs_11_cancel_rules_and_locked_edits(api, family):
    f = family
    out = send(api, f, "us", "mother", "3000", direction="OUTBOUND")
    r = api.patch(
        f"{base(f['h'])}/support/transfers/{out['id']}", {"amount": "3500"}, format="json"
    )
    assert r.status_code == 422 and r.data["error"]["code"] == "transfer_locked"
    r = api.patch(
        f"{base(f['h'])}/support/transfers/{out['id']}", {"note": "Hospital"}, format="json"
    )
    assert r.status_code == 200 and r.data["note"] == "Hospital"
    r = api.post(
        f"{base(f['h'])}/support/transfers/{out['id']}/cancel", {"reason": "Wrong"}, format="json"
    )
    assert r.status_code == 200 and r.data["status"] == "CANCELLED"
    assert flows(f["h"], "SUPPORT_OUT") == []
    inbound = receive(api, f, send(api, f, "son", "us", "2000"))
    r = api.post(f"{base(f['h'])}/support/transfers/{inbound['id']}/cancel", {}, format="json")
    assert r.status_code == 422 and r.data["error"]["code"] == "has_receipts"
    # Pending inbound can still be corrected.
    p = send(api, f, "son", "us", "900")
    r = api.patch(f"{base(f['h'])}/support/transfers/{p['id']}", {"amount": "950"}, format="json")
    assert r.status_code == 200 and r.data["pending"] == "950.00"


@db
def test_validation(api, family):
    f = family
    r = send(api, f, "son", "son", "100", expect=400)
    assert "receiver_id" in r["error"]["fields"]
    r = send(api, f, "son", "us", "100", on=today(f["h"], -2), expect=400)
    assert "transfer_date" in r["error"]["fields"]
    dup = api.post(
        f"{base(f['h'])}/support/contributors",
        {"name": "arjun", "relationship": "SON", "city": "Bengaluru"},
        format="json",
    )
    assert dup.status_code == 400
    api.patch(
        f"{base(f['h'])}/support/contributors/{f['mother']}", {"is_active": False}, format="json"
    )
    send(api, f, "us", "mother", "100", direction="OUTBOUND", expect=400)


@db
def test_support_permissions_and_isolation(api, family, alice, bob, bob_household):
    f = family
    viewer, member = make_user("viewer@example.com"), make_user("member@example.com")
    add_member(household=f["h"], user=viewer, role_code="viewer", added_by=alice)
    add_member(household=f["h"], user=member, role_code="member", added_by=alice)
    t = send(api, f, "son", "us", "1000")
    login(api, viewer)
    assert api.get(f"{base(f['h'])}/support/summary").status_code == 200
    send(api, f, "son", "us", "1000", expect=403)
    receive(api, f, t, expect=403)
    login(api, member)  # members add and confirm, but cannot cancel
    t = receive(api, f, t)
    r = api.post(f"{base(f['h'])}/support/transfers/{t['id']}/cancel", {}, format="json")
    assert r.status_code == 403
    login(api, bob)
    assert api.get(f"{base(f['h'])}/support/transfers").status_code == 404
    r = api.get(f"{base(bob_household)}/support/transfers/{t['id']}")
    assert r.status_code == 404
