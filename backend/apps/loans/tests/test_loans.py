"""Loans & EMI (design 2.9, 10.5, W5, W6; TC-LOAN-01 to 09)."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.ledger.serializers import household_today
from apps.loans import calc
from apps.loans.models import LoanInstallment
from apps.notifications.models import Notification
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def months_ago(h, n):
    return calc.add_months(household_today(h), -n, 5)


def add_loan(api, h, **extra):
    body = {
        "loan_type": "HOME",
        "lender_name": "SBI",
        "principal_amount": "1000000",
        "annual_rate": "9",
        "tenure_months": 240,
        "first_emi_date": str(months_ago(h, 30)),
        "disbursement_date": str(months_ago(h, 31)),
    }
    body.update(extra)
    r = api.post(f"{base(h)}/loans", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def pay(api, h, loan, **extra):
    row = loan["figures"]["next_installment"]
    body = {"payment_date": row["due_date"], **extra}
    r = api.post(f"{base(h)}/loans/{loan['id']}/payments", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def ledger(h):
    with household_context(h.id):
        return list(
            Transaction.objects.filter(source_type="LOAN_PAYMENT", is_void=False)
            .order_by("created_at")
            .values_list("flow_class", "amount")
        )


# ---- the arithmetic --------------------------------------------------------


def test_tc_loan_01_emi_matches_bank():
    assert calc.reducing_emi(1000000, 9, 240) == D("8997.26")
    first = calc.reducing_schedule(1000000, 9, D("8997.26"), date(2026, 1, 5), 5)[0]
    assert (first.interest_component, first.principal_component) == (D("7500.00"), D("1497.26"))
    assert first.closing_balance == D("998502.74")


def test_tc_loan_02_full_schedule_closes_at_zero():
    rows = calc.reducing_schedule(1000000, 9, D("8997.26"), date(2026, 1, 5), 5)
    assert len(rows) == 240
    assert sum(r.principal_component for r in rows) == D("1000000.00")
    assert rows[-1].closing_balance == D("0.00")
    assert all(r.emi_amount == D("8997.26") for r in rows[:-1])


def test_tc_loan_03_flat_rate():
    assert calc.flat_interest(50000, 12, 12) == D("6000.00")
    rows = calc.flat_schedule(50000, 12, 12, date(2026, 1, 31), 31)
    assert rows[0].emi_amount == D("4666.67")
    assert sum(r.principal_component for r in rows) == D("50000.00")
    assert sum(r.interest_component for r in rows) == D("6000.00")
    assert rows[-1].closing_balance == 0 and rows[-1].emi_amount == D("4666.63")
    assert rows[1].due_date == date(2026, 2, 28)  # 31st falls back to month end
    assert D("20") < calc.effective_annual_rate(50000, D("4666.67"), 12) < D("23")


def test_zero_interest_and_emi_too_small():
    assert calc.reducing_emi(30000, 0, 6) == D("5000.00")
    with pytest.raises(calc.EmiTooSmall):
        calc.reducing_schedule(1000000, 9, D("7000"), date(2026, 1, 5), 5)


# ---- through the API -------------------------------------------------------


@db
def test_preview_then_create_new_loan_with_disbursement(api, alice, alice_household):
    login(api, alice)
    p = api.post(
        f"{base(alice_household)}/loans/schedule-preview",
        {
            "principal_amount": "1000000",
            "annual_rate": "9",
            "tenure_months": 240,
            "first_emi_date": "2027-01-05",
        },
        format="json",
    )
    assert p.status_code == 200, p.data
    assert p.data["emi_amount"] == "8997.26" and len(p.data["rows"]) == 240
    loan = add_loan(api, alice_household, record_disbursement=True)
    assert loan["emi_amount"] == "8997.26" and loan["figures"]["outstanding"] == "1000000.00"
    assert loan["figures"]["remaining_count"] == 240
    with household_context(alice_household.id):
        received = Transaction.objects.get(flow_class="LOAN_RECEIVED")
    assert received.amount == D("1000000.00")
    # Borrowed money is not income.
    s = api.get(
        f"{base(alice_household)}/dashboard/summary?from={months_ago(alice_household, 32)}"
    ).data
    assert D(s["income"]) == 0


@db
def test_w5_running_loan_and_tc_loan_07_emi_posts_interest_and_principal(
    api, alice, alice_household
):
    login(api, alice)
    loan = add_loan(
        api,
        alice_household,
        is_running=True,
        principal_amount="2500000",
        opening_outstanding="1840000",
        annual_rate="8.75",
        tenure_months=180,
        first_emi_date=str(months_ago(alice_household, 1)),
    )
    emi = D(loan["emi_amount"])
    assert emi == calc.reducing_emi(1840000, D("8.75"), 180)
    detail = pay(api, alice_household, loan)
    interest = calc.money(D("1840000") * D("8.75") / 1200)
    assert ledger(alice_household) == [("EXPENSE", interest), ("LOAN_PRINCIPAL", emi - interest)]
    assert D(detail["figures"]["outstanding"]) == D("1840000") - (emi - interest)
    expenses = api.get(f"{base(alice_household)}/expenses").data["results"]
    assert len(expenses) == 1 and expenses[0]["category"]["name"] == "Loan interest"
    assert expenses[0]["can_edit"] is False
    day = detail["payments"][0]["payment_date"]
    s = api.get(f"{base(alice_household)}/dashboard/summary?from={day}&to={day}").data
    assert D(s["expense"]) == interest  # only the interest is an expense
    assert D(s["net_savings"]) == -emi  # but the whole EMI left the account
    assert D(s["debt_reduced"]) == emi - interest


@db
def test_tc_loan_08_bank_statement_split_wins(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(api, alice_household)
    detail = pay(api, alice_household, loan, principal_amount="1500.00", interest_amount="7497.26")
    assert detail["payments"][0]["split_source"] == "USER_OVERRIDE"
    assert D(detail["figures"]["outstanding"]) == D("998500.00")
    # The rest of the schedule now starts from the real balance.
    nxt = detail["figures"]["next_installment"]
    assert D(nxt["opening_balance"]) == D("998500.00")
    assert D(nxt["interest_component"]) == calc.money(D("998500") * D("0.0075"))


@db
def test_tc_loan_04_prepay_reduce_tenure_and_06_outstanding(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(api, alice_household)
    for _ in range(12):
        loan = pay(api, alice_household, loan)
    url = f"{base(alice_household)}/loans/{loan['id']}/prepayments"
    body = {
        "amount": "100000",
        "payment_date": str(household_today(alice_household)),
        "prepayment_option": "REDUCE_TENURE",
    }
    preview = api.post(url, {**body, "preview": True}, format="json")
    assert preview.status_code == 200, preview.data
    p = preview.data["preview"]
    assert p["new_emi"] == p["old_emi"] == "8997.26"
    assert p["new_months"] < p["old_months"] == 228
    assert D(p["interest_saved"]) > D("100000")
    done = api.post(url, body, format="json")
    assert done.status_code == 201, done.data
    after = done.data["loan"]
    principal_paid = sum(D(x["principal_amount"]) for x in after["payments"])
    assert D(after["figures"]["outstanding"]) == D("1000000") - principal_paid
    with household_context(alice_household.id):
        rows = LoanInstallment.objects.filter(loan_id=loan["id"])
        assert rows.filter(status="PAID").count() == 12
        assert rows.filter(status="SUPERSEDED").count() == 228
        current = rows.exclude(status="SUPERSEDED").order_by("installment_no")
        assert current.count() == 12 + p["new_months"]
        assert sum(r.principal_component for r in current.filter(status="SCHEDULED")) == D(
            after["figures"]["outstanding"]
        )
    assert ledger(alice_household)[-1] == ("LOAN_PRINCIPAL", D("100000.00"))


@db
def test_tc_loan_05_prepay_reduce_emi(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(api, alice_household)
    loan = pay(api, alice_household, loan)
    r = api.post(
        f"{base(alice_household)}/loans/{loan['id']}/prepayments",
        {
            "amount": "100000",
            "payment_date": str(household_today(alice_household)),
            "prepayment_option": "REDUCE_EMI",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    p = r.data["preview"]
    assert p["new_months"] == p["old_months"] == 239
    assert D(p["new_emi"]) < D("8997.26")
    assert r.data["loan"]["emi_amount"] == p["new_emi"]


@db
def test_tc_loan_09_rate_change_keep_emi(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(api, alice_household, annual_rate="8.5")
    for _ in range(24):
        loan = pay(api, alice_household, loan)
    url = f"{base(alice_household)}/loans/{loan['id']}/rate-changes"
    nxt = loan["figures"]["next_installment"]
    r = api.post(
        url, {"effective_date": nxt["due_date"], "new_rate": "9", "keep": "EMI"}, format="json"
    )
    assert r.status_code == 201, r.data
    p = r.data["preview"]
    assert p["new_emi"] == p["old_emi"]
    assert p["new_months"] > p["old_months"] == 216  # tenure extends
    assert r.data["loan"]["annual_rate"] == "9.000"
    with household_context(alice_household.id):
        paid = LoanInstallment.objects.filter(loan_id=loan["id"], status="PAID")
        assert paid.count() == 24 and set(paid.values_list("schedule_version", flat=True)) == {1}
    # Keep tenure instead: the EMI goes up, months stay.
    again = api.post(
        url,
        {
            "effective_date": str(calc.add_months(date.fromisoformat(nxt["due_date"]), 1)),
            "new_rate": "9.5",
            "keep": "TENURE",
            "preview": True,
        },
        format="json",
    )
    assert again.status_code == 200, again.data
    assert D(again.data["preview"]["new_emi"]) > D(again.data["preview"]["old_emi"])


@db
def test_undo_latest_payment_restores_schedule(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(api, alice_household)
    loan = pay(api, alice_household, loan)
    url = f"{base(alice_household)}/loans/{loan['id']}"
    r = api.post(
        f"{url}/prepayments",
        {
            "amount": "50000",
            "payment_date": str(household_today(alice_household)),
            "prepayment_option": "REDUCE_EMI",
        },
        format="json",
    )
    after = r.data["loan"]
    emi_payment = next(x for x in after["payments"] if x["payment_type"] == "EMI")
    prepay = next(x for x in after["payments"] if x["payment_type"] == "PREPAYMENT")
    blocked = api.post(f"{url}/payments/{emi_payment['id']}/void")
    assert blocked.status_code == 422
    undone = api.post(f"{url}/payments/{prepay['id']}/void")
    assert undone.status_code == 200, undone.data
    assert undone.data["emi_amount"] == "8997.26"
    assert undone.data["figures"]["remaining_count"] == 239
    with household_context(alice_household.id):
        assert not LoanInstallment.objects.filter(loan_id=loan["id"], status="SUPERSEDED").exists()
    assert ledger(alice_household) == [("EXPENSE", D("7500.00")), ("LOAN_PRINCIPAL", D("1497.26"))]


@db
def test_foreclosure_and_flat_rules(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(
        api,
        alice_household,
        interest_method="FLAT",
        principal_amount="50000",
        annual_rate="12",
        tenure_months=12,
        loan_type="CONSUMER",
        lender_name="Bajaj",
    )
    assert loan["emi_amount"] == "4666.67"
    url = f"{base(alice_household)}/loans/{loan['id']}"
    today = str(household_today(alice_household))
    assert (
        api.post(
            f"{url}/prepayments",
            {"amount": "1000", "payment_date": today, "prepayment_option": "REDUCE_EMI"},
            format="json",
        ).status_code
        == 422
    )
    loan = pay(api, alice_household, loan)
    r = api.post(
        f"{url}/close",
        {"payment_date": today, "interest_amount": "300", "charges_amount": "500"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["loan"]["status"] == "FORECLOSED"
    assert r.data["loan"]["figures"]["outstanding"] == "0.00"
    assert r.data["preview"]["total"] == str(D("50000") - D("4166.67") + 800)
    assert api.post(f"{url}/payments", {"payment_date": today}, format="json").status_code == 422


@db
def test_permissions_and_isolation(api, alice, bob, alice_household, bob_household):
    viewer, member = make_user("viewer@example.com"), make_user("member@example.com")
    add_member(household=alice_household, user=viewer, role_code="viewer", added_by=alice)
    add_member(household=alice_household, user=member, role_code="member", added_by=alice)
    login(api, alice)
    loan = add_loan(api, alice_household)
    login(api, viewer)
    assert api.get(f"{base(alice_household)}/loans").status_code == 200
    r = api.post(
        f"{base(alice_household)}/loans/{loan['id']}/payments",
        {"payment_date": loan["first_emi_date"]},
        format="json",
    )
    assert r.status_code == 403
    login(api, member)
    assert api.post(f"{base(alice_household)}/loans", {}, format="json").status_code == 403
    login(api, bob)
    assert api.get(f"{base(alice_household)}/loans").status_code == 404
    assert api.get(f"{base(bob_household)}/loans/{loan['id']}").status_code == 404


@db
def test_emi_due_alert_clears_once_paid(api, alice, alice_household):
    login(api, alice)
    loan = add_loan(
        api,
        alice_household,
        first_emi_date=str(household_today(alice_household) + timedelta(days=2)),
    )
    s = api.get(f"{base(alice_household)}/loans/summary").data
    assert s["active_count"] == 1 and s["next_due"]["amount"] == "8997.26"
    notes = api.get(f"{base(alice_household)}/notifications").data
    assert notes["unread"] == 1 and "EMI" in notes["results"][0]["title"]
    with household_context(alice_household.id, user_id=alice.pk):
        assert Notification.objects.filter(type="loan.emi_due").count() == 1
    # Paying early is allowed (payment date today); the alert then clears.
    pay(api, alice_household, loan, payment_date=str(household_today(alice_household)))
    assert api.get(f"{base(alice_household)}/notifications").data["unread"] == 0


@db
def test_edit_loan_details_and_full_schedule(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    loan = add_loan(api, h)
    url = f"{base(h)}/loans/{loan['id']}"
    r = api.patch(url, {"lender_name": "HDFC", "version": loan["version"]}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["lender_name"] == "HDFC"
    assert (
        api.patch(url, {"lender_name": "X", "version": loan["version"]}, format="json").status_code
        == 409
    )
    assert api.patch(url, {"lender_name": "X", "version": "abc"}, format="json").status_code == 409
    pay(api, h, loan, amount=str(loan["figures"]["next_installment"]["emi_amount"]))
    current = api.get(f"{url}/schedule").data
    everything = api.get(f"{url}/schedule?all=true").data
    assert len(everything) >= len(current) == loan["tenure_months"]
