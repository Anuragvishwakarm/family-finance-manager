"""Budgets (design 2.8, TC-BUD-01 and 02)."""

from datetime import timedelta
from decimal import Decimal

import pytest

from apps.core.tenancy import household_context
from apps.ledger.models import Transaction
from apps.ledger.serializers import household_today
from apps.notifications.models import Notification
from conftest import login

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def cats(api, h):
    return {c["name"]: c for c in api.get(f"{base(h)}/categories").data}


def month(h):
    return household_today(h).replace(day=1)


def spend(api, h, amount, name="Groceries", sub=None, day=None):
    c = cats(api, h)
    body = {
        "txn_date": str(day or household_today(h)),
        "amount": str(amount),
        "category_id": c[name]["id"],
    }
    if sub:
        body["subcategory_id"] = c[sub]["id"]
    r = api.post(f"{base(h)}/expenses", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def make_budget(api, h, lines, overall=None, start=None):
    c = cats(api, h)
    body = {
        "period_type": "MONTH",
        "period_start": str(start or month(h)),
        "overall_amount": overall,
        "lines": [
            {"category_id": c[name]["id"], "amount": str(amount)} for name, amount in lines.items()
        ],
    }
    r = api.post(f"{base(h)}/budgets", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def alerts(h, user):
    with household_context(h.id, user_id=user.pk):
        return list(
            Notification.objects.filter(type="budget.threshold").values_list("title", flat=True)
        )


@db
def test_tc_bud_01_alerts_fire_once(api, alice, alice_household):
    login(api, alice)
    make_budget(api, alice_household, {"Groceries": 10000})
    spend(api, alice_household, 8000)
    assert [a for a in alerts(alice_household, alice) if a.startswith("Groceries")] == [
        f"Groceries: 80% of the {month(alice_household):%B %Y} budget used"
    ]
    spend(api, alice_household, 2500)  # 10,500
    spend(api, alice_household, 100)
    grocery = [a for a in alerts(alice_household, alice) if a.startswith("Groceries")]
    assert len(grocery) == 2 and any("100%" in a for a in grocery)


@db
def test_editing_back_under_does_not_resend(api, alice, alice_household):
    login(api, alice)
    make_budget(api, alice_household, {"Groceries": 1000})
    t = spend(api, alice_household, 900)
    api.patch(f"{base(alice_household)}/expenses/{t['id']}", {"amount": "100"}, format="json")
    api.patch(f"{base(alice_household)}/expenses/{t['id']}", {"amount": "850"}, format="json")
    assert (
        len([a for a in alerts(alice_household, alice) if "80%" in a and a.startswith("Groceries")])
        == 1
    )


@db
def test_parent_line_includes_subcategories_and_void_reduces(api, alice, alice_household):
    login(api, alice)
    budget = make_budget(api, alice_household, {"Groceries": 5000, "Housing": 20000})
    spend(api, alice_household, 1000, "Groceries", "Milk and dairy")
    gone = spend(api, alice_household, 500, "Groceries")
    spend(api, alice_household, 300, "Shopping")  # no line
    api.post(f"{base(alice_household)}/expenses/{gone['id']}/void")
    p = api.get(f"{base(alice_household)}/budgets/{budget['id']}/progress").data
    groceries = next(line for line in p["lines"] if line["category"]["name"] == "Groceries")
    assert groceries["actual"] == Decimal("1000") and groceries["percent"] == 20
    assert groceries["remaining"] == Decimal("4000.00") and groceries["status"] == "OK"
    # No overall amount: overall = sum of lines, compared with spending in those lines.
    assert p["overall"]["amount"] == Decimal("25000.00") and p["overall"]["actual"] == Decimal(
        "1000"
    )
    assert p["total_expenses"] == Decimal("1300")


@db
def test_overall_amount_compares_with_all_expenses(api, alice, alice_household):
    login(api, alice)
    budget = make_budget(api, alice_household, {"Groceries": 5000}, overall="10000")
    spend(api, alice_household, 1000, "Groceries")
    spend(api, alice_household, 8500, "Shopping")
    p = api.get(f"{base(alice_household)}/budgets/{budget['id']}/progress").data
    assert p["overall"]["actual"] == Decimal("9500") and p["overall"]["status"] == "WARNING"


@db
def test_tc_bud_02_principal_and_support_not_counted(api, alice, alice_household):
    login(api, alice)
    budget = make_budget(api, alice_household, {"Groceries": 5000}, overall="10000")
    today = household_today(alice_household)
    with household_context(alice_household.id, user_id=alice.pk):
        for flow in ("LOAN_PRINCIPAL", "SUPPORT_OUT"):
            Transaction.objects.create(
                household=alice_household,
                txn_date=today,
                flow_class=flow,
                direction=-1,
                amount=Decimal("9000"),
            )
    p = api.get(f"{base(alice_household)}/budgets/{budget['id']}/progress").data
    assert p["overall"]["actual"] == 0 and p["total_expenses"] == 0


@db
def test_one_budget_per_period_and_copy(api, alice, alice_household):
    login(api, alice)
    budget = make_budget(api, alice_household, {"Groceries": 5000}, overall="20000")
    c = cats(api, alice_household)
    dup = api.post(
        f"{base(alice_household)}/budgets",
        {
            "period_type": "MONTH",
            "period_start": str(month(alice_household)),
            "overall_amount": "1",
        },
        format="json",
    )
    assert dup.status_code == 400
    nxt = (month(alice_household) + timedelta(days=32)).replace(day=1)
    r = api.post(
        f"{base(alice_household)}/budgets/{budget['id']}/copy",
        {"period_start": str(nxt)},
        format="json",
    )
    assert r.status_code == 201
    assert (
        r.data["overall_amount"] == "20000.00"
        and str(r.data["lines"][0]["category_id"]) == c["Groceries"]["id"]
    )
    again = api.post(
        f"{base(alice_household)}/budgets/{budget['id']}/copy",
        {"period_start": str(nxt)},
        format="json",
    )
    assert again.status_code == 400


@db
def test_validation(api, alice, alice_household):
    login(api, alice)
    c = cats(api, alice_household)
    url = f"{base(alice_household)}/budgets"
    m = str(month(alice_household))
    assert (
        api.post(url, {"period_type": "MONTH", "period_start": m}, format="json").status_code == 400
    )
    mid = str(month(alice_household).replace(day=15))
    assert (
        api.post(
            url, {"period_type": "MONTH", "period_start": mid, "overall_amount": "5"}, format="json"
        ).status_code
        == 400
    )
    both = {
        "period_type": "MONTH",
        "period_start": m,
        "lines": [
            {"category_id": c["Groceries"]["id"], "amount": "100"},
            {"category_id": c["Milk and dairy"]["id"], "amount": "50"},
        ],
    }
    assert api.post(url, both, format="json").status_code == 400
    salary = {
        "period_type": "MONTH",
        "period_start": m,
        "lines": [{"category_id": c["Salary"]["id"], "amount": "1"}],
    }
    assert api.post(url, salary, format="json").status_code == 400
    year = {
        "period_type": "YEAR",
        "period_start": "2026-01-01",
        "year_basis": "FY",
        "overall_amount": "100",
    }
    assert api.post(url, year, format="json").status_code == 400  # FY starts in April
    year["period_start"] = "2026-04-01"
    r = api.post(url, year, format="json")
    assert (
        r.status_code == 201
        and r.data["label"] == "FY 2026-27"
        and r.data["period_end"] == "2027-03-31"
    )


@db
def test_current_and_compare(api, alice, alice_household):
    login(api, alice)
    assert api.get(f"{base(alice_household)}/budgets/current").data == {
        "budget": None,
        "progress": None,
    }
    make_budget(api, alice_household, {"Groceries": 4000})
    spend(api, alice_household, 1000)
    cur = api.get(f"{base(alice_household)}/budgets/current").data
    assert (
        cur["budget"]["lines"][0]["amount"] == "4000.00"
        and cur["progress"]["overall"]["percent"] == 25
    )
    rows = api.get(f"{base(alice_household)}/budgets/compare").data
    assert len(rows) == 1 and rows[0]["actual"] == Decimal("1000")


@db
def test_viewer_sees_but_cannot_change(api, alice, alice_household):
    from apps.households.services import add_member
    from conftest import make_user

    viewer = make_user("viewer@example.com")
    add_member(household=alice_household, user=viewer, role_code="viewer", added_by=alice)
    login(api, alice)
    budget = make_budget(api, alice_household, {"Groceries": 100})
    spend(api, alice_household, 90)
    login(api, viewer)
    assert api.get(f"{base(alice_household)}/budgets/{budget['id']}/progress").status_code == 200
    assert api.delete(f"{base(alice_household)}/budgets/{budget['id']}").status_code == 403
    # Viewers have budget.view, so they got the 80% alert too.
    assert len(alerts(alice_household, viewer)) >= 1


@db
def test_edit_filter_delete_and_validation(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    b = make_budget(api, h, {"Groceries": 8000}, overall="20000")
    url = f"{base(h)}/budgets/{b['id']}"
    c = cats(api, h)

    r = api.patch(
        url, {"lines": [{"category_id": c["Groceries"]["id"], "amount": "9000"}]}, format="json"
    )
    assert r.status_code == 200, r.data
    assert r.data["lines"][0]["amount"] == "9000.00"

    def ids(kind):
        return [x["id"] for x in api.get(f"{base(h)}/budgets?period_type={kind}").data["results"]]

    assert ids("MONTH") == [b["id"]]
    assert ids("YEAR") == []

    for bad in (
        {"overall_amount": "0"},
        {"lines": [{"category_id": c["Groceries"]["id"], "amount": "-1"}]},
        {"lines": [{"category_id": c["Groceries"]["id"], "amount": "1"}] * 2},
    ):
        assert api.patch(url, bad, format="json").status_code == 400, bad

    assert api.get(f"{base(h)}/budgets/current?date=18-12-2026").status_code == 400
    assert api.get(f"{base(h)}/budgets/compare?months=six").status_code == 400

    assert api.delete(url).status_code == 204
    assert api.get(url).status_code == 404
    assert api.get(f"{base(h)}/budgets/current").data == {"budget": None, "progress": None}
