"""Income, expenses and dashboard numbers (design 2.3 to 2.5 tests)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from apps.core.tenancy import household_context
from apps.households.models import Household
from apps.households.services import add_member
from apps.ledger.models import Transaction
from conftest import login, make_user

db = pytest.mark.django_db
TODAY = date.today()


def base(h):
    return f"/api/v1/households/{h.id}"


def cat(api, h, name, kind="EXPENSE"):
    rows = api.get(f"{base(h)}/categories?kind={kind}").data
    return next(r for r in rows if r["name"] == name)


def method(api, h, label):
    return next(m for m in api.get(f"{base(h)}/payment-methods").data if m["label"] == label)


def add_expense(api, h, amount="250.00", name="Groceries", **extra):
    body = {
        "txn_date": str(extra.pop("txn_date", TODAY)),
        "amount": amount,
        "category_id": cat(api, h, name)["id"],
    }
    body.update(extra)
    return api.post(f"{base(h)}/expenses", body, format="json")


def add_income(api, h, amount="50000.00", name="Salary", **extra):
    body = {
        "txn_date": str(extra.pop("txn_date", TODAY)),
        "amount": amount,
        "category_id": cat(api, h, name, "INCOME")["id"],
    }
    body.update(extra)
    return api.post(f"{base(h)}/income", body, format="json")


@pytest.fixture
def family(alice, alice_household):
    """Alice is Admin; Bob is a Family Member; Vera is a Viewer."""
    bob = make_user("bob.member@example.com", full_name="Bob")
    vera = make_user("vera@example.com", full_name="Vera")
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    add_member(household=alice_household, user=vera, role_code="viewer", added_by=alice)
    return alice_household, alice, bob, vera


# --- Adding entries -------------------------------------------------------------


@db
def test_quick_expense_takes_regular_or_extra_from_category(api, alice, alice_household):
    login(api, alice)
    r = add_expense(
        api, alice_household, payment_method_id=method(api, alice_household, "UPI")["id"]
    )
    assert r.status_code == 201, r.data
    assert r.data["flow_class"] == "EXPENSE" and r.data["direction"] == -1
    assert r.data["nature"] == "REGULAR" and r.data["scope"] == "FAMILY"
    assert r.data["payment_method"]["name"] == "UPI"
    sweets = add_expense(api, alice_household, "120", "Food and dining")
    assert sweets.data["nature"] == "EXTRA"


@db
@pytest.mark.parametrize("amount", ["0", "-5", "10.555", "100000000.01", "abc"])
def test_bad_amounts_are_rejected(api, alice, alice_household, amount):
    login(api, alice)
    r = add_expense(api, alice_household, amount)
    assert r.status_code == 400 and "amount" in r.data["error"]["fields"]


@db
def test_date_more_than_a_year_ahead_is_rejected(api, alice, alice_household):
    login(api, alice)
    r = add_expense(api, alice_household, txn_date=TODAY + timedelta(days=400))
    assert r.status_code == 400 and "txn_date" in r.data["error"]["fields"]


@db
def test_subcategory_must_belong_to_category(api, alice, alice_household):
    login(api, alice)
    rows = api.get(f"{base(alice_household)}/categories").data
    housing = next(r for r in rows if r["name"] == "Housing")
    rent = next(r for r in rows if r["name"] == "Rent")
    milk = next(r for r in rows if r["name"] == "Milk and dairy")
    ok = add_expense(api, alice_household, "15000", "Housing", subcategory_id=rent["id"])
    assert ok.status_code == 201 and ok.data["subcategory"]["name"] == "Rent"
    bad = add_expense(api, alice_household, "60", "Housing", subcategory_id=milk["id"])
    assert bad.status_code == 400 and "subcategory_id" in bad.data["error"]["fields"]
    assert housing["id"] == str(ok.data["category"]["id"])


@db
def test_income_category_cannot_be_used_for_expense(api, alice, alice_household):
    login(api, alice)
    salary = cat(api, alice_household, "Salary", "INCOME")
    r = api.post(
        f"{base(alice_household)}/expenses",
        {"txn_date": str(TODAY), "amount": "10", "category_id": salary["id"]},
    )
    assert r.status_code == 400


@db
def test_another_households_category_or_person_is_rejected(
    api, alice, bob, alice_household, bob_household
):
    login(api, bob)
    bob_cat = cat(api, bob_household, "Groceries")
    person = api.post(f"{base(bob_household)}/people", {"name": "Bob's dad"}).data
    login(api, alice)
    url = f"{base(alice_household)}/expenses"
    r = api.post(url, {"txn_date": str(TODAY), "amount": "10", "category_id": bob_cat["id"]})
    assert r.status_code == 400
    r = add_expense(api, alice_household, paid_by_person_id=person["id"])
    assert r.status_code == 400 and "paid_by_person_id" in r.data["error"]["fields"]


@db
def test_archived_category_is_rejected_for_new_entries(api, alice, alice_household):
    login(api, alice)
    travel = cat(api, alice_household, "Travel")
    api.post(f"{base(alice_household)}/categories/{travel['id']}/archive")
    r = api.post(
        f"{base(alice_household)}/expenses",
        {"txn_date": str(TODAY), "amount": "10", "category_id": travel["id"]},
    )
    assert r.status_code == 400


@db
def test_income_is_not_an_expense(api, alice, alice_household):
    login(api, alice)
    add_income(api, alice_household)
    add_expense(api, alice_household, "300")
    expenses = api.get(f"{base(alice_household)}/expenses").data
    income = api.get(f"{base(alice_household)}/income").data
    assert expenses["count"] == 1 and Decimal(expenses["total_amount"]) == Decimal("300")
    assert income["count"] == 1 and income["results"][0]["flow_class"] == "INCOME"
    assert "scope" not in api.post(f"{base(alice_household)}/income", {}).data["error"]["fields"]


@db
def test_viewer_can_read_but_not_add(api, family):
    h, alice, bob, vera = family
    login(api, vera)
    assert api.get(f"{base(h)}/expenses").status_code == 200
    login(api, alice)
    groceries = cat(api, h, "Groceries")["id"]
    login(api, vera)
    r = api.post(
        f"{base(h)}/expenses", {"txn_date": str(TODAY), "amount": "1", "category_id": groceries}
    )
    assert r.status_code == 403


@db
def test_outsider_gets_404(api, bob, alice_household):
    login(api, bob)
    assert api.get(f"{base(alice_household)}/expenses").status_code == 404
    assert api.get(f"{base(alice_household)}/dashboard/summary").status_code == 404


# --- Changing entries -------------------------------------------------------------


@db
def test_member_edits_own_but_not_others(api, family):
    h, alice, bob, _ = family
    login(api, alice)
    alices = add_expense(api, h, "500").data
    login(api, bob)
    bobs = add_expense(api, h, "80").data
    assert bobs["can_edit"] is True
    r = api.patch(f"{base(h)}/expenses/{bobs['id']}", {"amount": "90"}, format="json")
    assert r.status_code == 200 and r.data["amount"] == "90.00" and r.data["version"] == 2
    listed = {t["id"]: t for t in api.get(f"{base(h)}/expenses").data["results"]}
    assert listed[alices["id"]]["can_edit"] is False
    assert (
        api.patch(f"{base(h)}/expenses/{alices['id']}", {"amount": "1"}, format="json").status_code
        == 403
    )
    assert api.post(f"{base(h)}/expenses/{alices['id']}/void").status_code == 403
    # Admin can change anyone's entry.
    login(api, alice)
    assert (
        api.patch(
            f"{base(h)}/expenses/{bobs['id']}", {"description": "Milk"}, format="json"
        ).status_code
        == 200
    )


@db
def test_edit_is_audited_with_old_and_new_values(api, alice, alice_household):
    login(api, alice)
    t = add_expense(api, alice_household, "100").data
    api.patch(f"{base(alice_household)}/expenses/{t['id']}", {"amount": "120"}, format="json")
    log = api.get(f"{base(alice_household)}/audit-logs").data["results"]
    entry = next(e for e in log if e["action"] == "expense.updated")
    assert entry["changes"]["amount"] == ["100.00", "120.00"]


@db
def test_stale_version_is_a_conflict(api, alice, alice_household):
    login(api, alice)
    t = add_expense(api, alice_household, "100").data
    url = f"{base(alice_household)}/expenses/{t['id']}"
    assert api.patch(url, {"amount": "110", "version": 1}, format="json").status_code == 200
    r = api.patch(url, {"amount": "120", "version": 1}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "version_conflict"


@db
def test_void_keeps_history_but_leaves_totals(api, alice, alice_household):
    login(api, alice)
    keep = add_expense(api, alice_household, "100").data
    gone = add_expense(api, alice_household, "40").data
    r = api.post(f"{base(alice_household)}/expenses/{gone['id']}/void", {"reason": "Typed twice"})
    assert r.status_code == 200 and r.data["is_void"] is True and r.data["can_edit"] is False
    listed = api.get(f"{base(alice_household)}/expenses").data
    assert [t["id"] for t in listed["results"]] == [keep["id"]]
    assert Decimal(listed["total_amount"]) == Decimal("100")
    history = api.get(f"{base(alice_household)}/expenses?include_void=true").data
    assert history["count"] == 2 and Decimal(history["total_amount"]) == Decimal("100")
    again = api.patch(
        f"{base(alice_household)}/expenses/{gone['id']}", {"amount": "1"}, format="json"
    )
    assert again.status_code == 422
    summary = api.get(f"{base(alice_household)}/dashboard/summary").data
    assert Decimal(summary["expense"]) == Decimal("100")


@db
def test_changing_category_drops_a_subcategory_that_no_longer_fits(api, alice, alice_household):
    login(api, alice)
    rent = next(
        r for r in api.get(f"{base(alice_household)}/categories").data if r["name"] == "Rent"
    )
    t = add_expense(api, alice_household, "9000", "Housing", subcategory_id=rent["id"]).data
    r = api.patch(
        f"{base(alice_household)}/expenses/{t['id']}",
        {"category_id": cat(api, alice_household, "Utilities")["id"]},
        format="json",
    )
    assert r.status_code == 200 and r.data["subcategory"] is None


# --- Personal entries -------------------------------------------------------------


@db
def test_personal_expense_hidden_from_other_members(api, family):
    h, alice, bob, vera = family
    login(api, bob)
    mine = add_expense(api, h, "700", "Shopping", scope="PERSONAL").data
    add_expense(api, h, "100")
    assert any(t["id"] == mine["id"] for t in api.get(f"{base(h)}/expenses").data["results"])
    login(api, vera)
    ids = [t["id"] for t in api.get(f"{base(h)}/expenses").data["results"]]
    assert mine["id"] not in ids and len(ids) == 1
    assert api.get(f"{base(h)}/expenses/{mine['id']}").status_code == 404
    summary = api.get(f"{base(h)}/dashboard/summary").data
    assert Decimal(summary["expense"]) == Decimal("100") and summary["some_personal_hidden"] is True
    # Admins see personal entries by default.
    login(api, alice)
    summary = api.get(f"{base(h)}/dashboard/summary").data
    assert (
        Decimal(summary["expense"]) == Decimal("800") and summary["some_personal_hidden"] is False
    )


@db
def test_household_setting_can_show_personal_to_everyone(api, family):
    h, alice, bob, vera = family
    login(api, bob)
    mine = add_expense(api, h, "700", scope="PERSONAL").data
    login(api, alice)
    api.patch(f"{base(h)}", {"personal_visibility": Household.PersonalVisibility.ALL_MEMBERS})
    login(api, vera)
    assert any(t["id"] == mine["id"] for t in api.get(f"{base(h)}/expenses").data["results"])


# --- Duplicates and retries -------------------------------------------------------


@db
def test_duplicate_warning(api, alice, alice_household):
    login(api, alice)
    groceries = cat(api, alice_household, "Groceries")["id"]
    first = add_expense(api, alice_household, "250", reference_no="UTR123").data
    url = f"{base(alice_household)}/expenses/check-duplicate"
    same = api.post(url, {"amount": "250", "category_id": groceries, "txn_date": str(TODAY)})
    assert [d["id"] for d in same.data["duplicates"]] == [first["id"]]
    other = api.post(url, {"amount": "251", "category_id": groceries, "txn_date": str(TODAY)})
    assert other.data["duplicates"] == []
    by_ref = api.post(
        url,
        {
            "amount": "999",
            "category_id": groceries,
            "txn_date": "2026-01-01",
            "reference_no": "UTR123",
        },
    )
    assert len(by_ref.data["duplicates"]) == 1


@db
def test_idempotency_key_prevents_double_save(api, alice, alice_household):
    login(api, alice)
    groceries = cat(api, alice_household, "Groceries")["id"]
    body = {"txn_date": str(TODAY), "amount": "99", "category_id": groceries}
    url = f"{base(alice_household)}/expenses"
    first = api.post(url, body, HTTP_IDEMPOTENCY_KEY="tap-1")
    # on_commit does not fire inside the test transaction, so run it ourselves.
    for _, callback, _ in connection.run_on_commit:
        callback()
    second = api.post(url, body, HTTP_IDEMPOTENCY_KEY="tap-1")
    assert first.status_code == second.status_code == 201
    assert second["Idempotent-Replay"] == "true" and second.data["id"] == first.data["id"]
    assert api.get(url).data["count"] == 1
    assert api.post(url, body, HTTP_IDEMPOTENCY_KEY="tap-2").data["id"] != first.data["id"]


# --- Dashboard -----------------------------------------------------------------------


@db
def test_dashboard_totals_and_breakdown(api, alice, alice_household):
    login(api, alice)
    h = alice_household
    first = TODAY.replace(day=1)
    add_income(api, h, "80000", txn_date=first)
    add_expense(api, h, "3000", "Groceries", txn_date=first)
    add_expense(api, h, "1200", "Food and dining", txn_date=first)  # EXTRA
    add_expense(api, h, "500", "Groceries", txn_date=first - timedelta(days=1))  # last month
    s = api.get(f"{base(h)}/dashboard/summary").data
    assert Decimal(s["income"]) == Decimal("80000")
    assert Decimal(s["expense"]) == Decimal("4200")
    assert Decimal(s["net_savings"]) == Decimal("75800")
    assert Decimal(s["regular"]) == Decimal("3000") and Decimal(s["extra"]) == Decimal("1200")
    assert Decimal(s["previous"]["expense"]) == Decimal("500")
    assert s["from"] == first
    breakdown = api.get(f"{base(h)}/dashboard/category-breakdown").data
    assert [(b["name"], b["amount"]) for b in breakdown] == [
        ("Groceries", Decimal("3000.00")),
        ("Food and dining", Decimal("1200.00")),
    ]
    trend = api.get(f"{base(h)}/dashboard/trend?months=3").data
    assert len(trend) == 3 and trend[-1]["month"] == first
    assert trend[-1]["expense"] == Decimal("4200.00") and trend[-2]["expense"] == Decimal("500.00")


@db
def test_member_without_income_permission_sees_no_income(api, family):
    h, alice, bob, _ = family
    login(api, alice)
    add_income(api, h)
    member = next(
        m for m in api.get(f"{base(h)}/members").data["results"] if m["user_id"] == str(bob.pk)
    )
    api.put(
        f"{base(h)}/members/{member['id']}/permissions",
        {"overrides": {"income.view": False}},
        format="json",
    )
    login(api, bob)
    s = api.get(f"{base(h)}/dashboard/summary").data
    assert s["can_see_income"] is False and Decimal(s["income"]) == 0
    assert api.get(f"{base(h)}/income").status_code == 403
    assert all(
        t["flow_class"] != "INCOME" for t in api.get(f"{base(h)}/transactions").data["results"]
    )


@db
def test_custom_period_and_bad_dates(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/dashboard/summary"
    assert api.get(f"{url}?from=2026-04-01&to=2027-03-31").status_code == 200
    assert api.get(f"{url}?from=2026-05-01&to=2026-04-01").status_code == 400
    assert api.get(f"{url}?from=yesterday").status_code == 400


# --- Database locks ---------------------------------------------------------------


@db
def test_transactions_table_has_forced_rls():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity "
            "AND relname IN ('transactions', 'categories', 'payment_methods')"
        )
        assert len(cursor.fetchall()) == 3


@db
def test_database_refuses_a_category_from_another_household(alice, alice_household, bob_household):
    from apps.catalog.models import Category

    with household_context(bob_household.id):
        bob_category_id = Category.objects.filter(parent__isnull=True).values_list("id", flat=True)[
            0
        ]
    with household_context(alice_household.id, user_id=alice.pk):
        with pytest.raises(IntegrityError), transaction.atomic():
            Transaction.objects.create(
                household=alice_household,
                txn_date=TODAY,
                flow_class="EXPENSE",
                direction=-1,
                amount=Decimal("10"),
                category_id=bob_category_id,
            )


@db
def test_database_refuses_zero_amount_and_missing_category(alice, alice_household):
    from apps.catalog.models import Category

    with household_context(alice_household.id, user_id=alice.pk):
        category = Category.objects.filter(kind="EXPENSE").first()
        for bad in (
            {"amount": Decimal("0"), "category": category},
            {"amount": Decimal("5"), "category": None},
        ):
            with pytest.raises(IntegrityError), transaction.atomic():
                Transaction.objects.create(
                    household=alice_household,
                    txn_date=TODAY,
                    flow_class="EXPENSE",
                    direction=-1,
                    **bad,
                )
