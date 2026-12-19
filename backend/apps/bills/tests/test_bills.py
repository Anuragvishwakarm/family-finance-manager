"""Bills (design 2.7 tests and TC-BILL-01 to 04)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.bills.models import Bill
from apps.bills.services import due_date_for, ensure_bills, flag_overdue, is_overdue
from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.ledger.serializers import household_today
from apps.notifications.models import Notification
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def cat(api, h, name):
    return next(c for c in api.get(f"{base(h)}/categories?kind=EXPENSE").data if c["name"] == name)


def add_account(api, h, **extra):
    utilities = cat(api, h, "Utilities")
    electricity = next(
        c for c in api.get(f"{base(h)}/categories").data if c["name"] == "Electricity"
    )
    body = {
        "provider_name": "Electricity - BSES",
        "category_id": utilities["id"],
        "subcategory_id": electricity["id"],
        "consumer_number": "1234567890",
        "usual_amount": "2000",
        "due_day": 10,
    }
    body.update(extra)
    r = api.post(f"{base(h)}/bill-accounts", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def this_months_bill(api, h):
    bills = api.get(f"{base(h)}/bills").data
    assert len(bills) == 1
    return bills[0]


def pay(api, h, bill, amount, **extra):
    body = {"payment_date": str(household_today(h)), "amount": amount, **extra}
    return api.post(f"{base(h)}/bills/{bill['id']}/payments", body, format="json")


def expense_rows(h):
    with household_context(h.id):
        return list(
            Transaction.objects.filter(source_type="BILL_PAYMENT").values("amount", "is_void")
        )


@db
def test_account_creates_this_months_bill_as_unpaid_without_ledger_row(api, alice, alice_household):
    login(api, alice)
    account = add_account(api, alice_household)
    assert account["consumer_number_masked"] == "••••7890" and "consumer_number" not in account
    bill = this_months_bill(api, alice_household)
    assert (
        bill["status"] == "UNPAID" and bill["amount"] == "2000.00" and bill["is_estimate"] is True
    )
    assert bill["due_date"].endswith("-10")
    assert expense_rows(alice_household) == []


@db
def test_generation_is_safe_to_repeat(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    today = household_today(alice_household)
    with household_context(alice_household.id, user_id=alice.pk):
        ensure_bills(alice_household, today)
        ensure_bills(alice_household, today)
        assert Bill.objects.filter(billing_month=today.replace(day=1)).count() == 1


@db
def test_due_day_moves_to_end_of_short_month(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household, due_day=31, provider_name="Society maintenance")
    from apps.bills.models import BillAccount

    with household_context(alice_household.id):
        account = BillAccount.objects.get()
    assert due_date_for(account, date(2027, 2, 1)) == date(2027, 2, 28)
    assert due_date_for(account, date(2028, 2, 1)) == date(2028, 2, 29)


@db
def test_full_payment_posts_exactly_one_expense(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    bill = this_months_bill(api, alice_household)
    # The real bill came: edit the amount, then pay it.
    edited = api.patch(
        f"{base(alice_household)}/bills/{bill['id']}", {"amount": "2340"}, format="json"
    )
    assert edited.status_code == 200 and edited.data["is_estimate"] is False
    r = pay(api, alice_household, bill, "2340", reference_no="UPI123")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "PAID" and r.data["amount_paid"] == "2340.00"
    assert expense_rows(alice_household) == [{"amount": Decimal("2340.00"), "is_void": False}]
    expenses = api.get(f"{base(alice_household)}/expenses").data["results"]
    assert expenses[0]["subcategory"]["name"] == "Electricity"
    assert expenses[0]["source_type"] == "BILL_PAYMENT" and expenses[0]["can_edit"] is False
    assert pay(api, alice_household, bill, "1").status_code == 422  # already paid


@db
def test_tc_bill_02_partial_then_rest(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household, usual_amount="2340")
    bill = this_months_bill(api, alice_household)
    assert pay(api, alice_household, bill, "1000").data["status"] == "PARTIALLY_PAID"
    r = pay(api, alice_household, bill, "1340")
    assert r.data["status"] == "PAID"
    rows = expense_rows(alice_household)
    assert len(rows) == 2 and sum(r["amount"] for r in rows) == Decimal("2340")


@db
def test_tc_bill_03_overpayment_needs_late_fee(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household, usual_amount="2340")
    bill = this_months_bill(api, alice_household)
    r = pay(api, alice_household, bill, "3000")
    assert r.status_code == 422 and r.data["error"]["code"] == "overpayment"
    r = pay(api, alice_household, bill, "3000", includes_late_fee=True)
    assert r.status_code == 201 and r.data["amount"] == "3000.00" and r.data["status"] == "PAID"
    log = api.get(f"{base(alice_household)}/audit-logs").data["results"]
    assert any(e["action"] == "bill.amount_changed" for e in log)


@db
def test_tc_bill_04_void_payment_reverts(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    bill = this_months_bill(api, alice_household)
    paid = pay(api, alice_household, bill, "2000").data
    payment_id = paid["payments"][0]["id"]
    r = api.post(f"{base(alice_household)}/bills/{bill['id']}/payments/{payment_id}/void")
    assert r.status_code == 200 and r.data["status"] == "UNPAID" and r.data["amount_paid"] == "0.00"
    assert expense_rows(alice_household) == [{"amount": Decimal("2000.00"), "is_void": True}]
    again = api.post(f"{base(alice_household)}/bills/{bill['id']}/payments/{payment_id}/void")
    assert again.status_code == 422


@db
def test_linked_expense_cannot_be_edited_from_expenses(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    bill = this_months_bill(api, alice_household)
    pay(api, alice_household, bill, "2000")
    txn = api.get(f"{base(alice_household)}/expenses").data["results"][0]
    r = api.patch(f"{base(alice_household)}/expenses/{txn['id']}", {"amount": "1"}, format="json")
    assert r.status_code in (403, 422)


@db
def test_one_bill_per_account_per_month(api, alice, alice_household):
    login(api, alice)
    account = add_account(api, alice_household)
    month = household_today(alice_household).replace(day=1)
    r = api.post(
        f"{base(alice_household)}/bills",
        {"account_id": account["id"], "billing_month": str(month), "amount": "500"},
        format="json",
    )
    assert r.status_code == 400 and "billing_month" in r.data["error"]["fields"]


@db
def test_cancel_only_unpaid(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    bill = this_months_bill(api, alice_household)
    pay(api, alice_household, bill, "500")
    assert api.post(f"{base(alice_household)}/bills/{bill['id']}/cancel").status_code == 422
    add_account(api, alice_household, provider_name="Wi-Fi - Airtel", usual_amount="999")
    wifi = next(
        b
        for b in api.get(f"{base(alice_household)}/bills").data
        if b["account"]["provider_name"] == "Wi-Fi - Airtel"
    )
    r = api.post(f"{base(alice_household)}/bills/{wifi['id']}/cancel")
    assert r.status_code == 200 and r.data["status"] == "CANCELLED"


@db
def test_tc_bill_01_overdue_after_due_date_in_ist_and_alert_once(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    with household_context(alice_household.id, user_id=alice.pk):
        bill = Bill.objects.get(billing_month=household_today(alice_household).replace(day=1))
        Bill.objects.exclude(pk=bill.pk).delete()  # keep next month's bill out of this test
        assert not is_overdue(bill, bill.due_date)
        assert is_overdue(bill, bill.due_date + timedelta(days=1))
        flag_overdue(alice_household, bill.due_date + timedelta(days=1))
        flag_overdue(alice_household, bill.due_date + timedelta(days=2))
        assert Notification.objects.filter(type="bill.overdue").count() == 1
    # Paying the bill clears the alert the next time the bell loads.
    notes = api.get(f"{base(alice_household)}/notifications").data
    assert notes["unread"] == 1
    assert pay(api, alice_household, {"id": str(bill.id)}, "2000").status_code == 201
    notes = api.get(f"{base(alice_household)}/notifications").data
    assert notes["unread"] == 0 and notes["results"][0]["read_at"] is not None


@db
def test_member_can_pay_but_not_manage_viewer_cannot_pay(api, alice, alice_household):
    member = make_user("m@example.com")
    viewer = make_user("v@example.com")
    add_member(household=alice_household, user=member, role_code="member", added_by=alice)
    add_member(household=alice_household, user=viewer, role_code="viewer", added_by=alice)
    login(api, alice)
    add_account(api, alice_household)
    bill = this_months_bill(api, alice_household)
    login(api, viewer)
    assert api.get(f"{base(alice_household)}/bills").status_code == 200
    assert pay(api, alice_household, bill, "100").status_code == 403
    login(api, member)
    assert pay(api, alice_household, bill, "100").status_code == 201
    assert api.post(f"{base(alice_household)}/bill-accounts", {}, format="json").status_code == 403


@db
def test_summary(api, alice, alice_household):
    login(api, alice)
    add_account(api, alice_household)
    add_account(api, alice_household, provider_name="Wi-Fi - Airtel", usual_amount="999")
    bills = api.get(f"{base(alice_household)}/bills").data
    pay(api, alice_household, bills[0], bills[0]["amount"])
    s = api.get(f"{base(alice_household)}/bills/summary").data
    assert s["count"] == 2 and s["paid_count"] == 1
    assert Decimal(s["total"]) == Decimal("2999")


@db
def test_outsider_and_other_households_account(api, alice, bob, alice_household, bob_household):
    login(api, alice)
    account = add_account(api, alice_household)
    login(api, bob)
    assert api.get(f"{base(alice_household)}/bills").status_code == 404
    r = api.post(
        f"{base(bob_household)}/bills",
        {"account_id": account["id"], "billing_month": "2026-12-01", "amount": "5"},
        format="json",
    )
    assert r.status_code == 400
