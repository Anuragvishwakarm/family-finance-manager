"""Money accounts: balances, card dues, transfers and statements."""

from datetime import timedelta

import pytest

from apps.households.services import add_member
from apps.ledger.serializers import household_today
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def cat(api, h, name, kind="EXPENSE"):
    return next(r for r in api.get(f"{base(h)}/categories?kind={kind}").data if r["name"] == name)


def account(api, h, name, kind="BANK", opening="0", **extra):
    body = {
        "name": name,
        "kind": kind,
        "opening_balance": opening,
        "opening_date": str(household_today(h) - timedelta(days=30)),
        **extra,
    }
    r = api.post(f"{base(h)}/accounts", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def entry(api, h, kind, amount, acc, name, back=1):
    k = "INCOME" if kind == "income" else "EXPENSE"
    body = {
        "txn_date": str(household_today(h) - timedelta(days=back)),
        "amount": amount,
        "category_id": cat(api, h, name, k)["id"],
        "account_id": acc["id"] if acc else None,
    }
    r = api.post(f"{base(h)}/{kind}", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def move(api, h, src, dst, amount, back=1, expect=201):
    body = {
        "from_account_id": src["id"],
        "to_account_id": dst["id"],
        "amount": amount,
        "transfer_date": str(household_today(h) - timedelta(days=back)),
    }
    r = api.post(f"{base(h)}/account-transfers", body, format="json")
    assert r.status_code == expect, r.data
    return r.data


def balances(api, h):
    return {a["name"]: a for a in api.get(f"{base(h)}/accounts").data}


@db
def test_balances_card_dues_and_transfers_never_touch_totals(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    sbi = account(api, h, "SBI Savings", institution="SBI", last4="4321", opening="50000")
    cash = account(api, h, "Cash at home", "CASH", "2000")
    card = account(api, h, "HDFC Card", "CREDIT_CARD", "1500", credit_limit="100000")
    assert sbi["masked_number"] == "•••• 4321"

    totals_before = api.get(f"{base(h)}/dashboard/summary").data
    entry(api, h, "income", "80000", sbi, "Salary", back=5)
    entry(api, h, "expenses", "350", cash, "Groceries")
    entry(api, h, "expenses", "4000", card, "Shopping")
    entry(api, h, "expenses", "100", None, "Groceries")  # no account: allowed
    move(api, h, sbi, cash, "5000")  # ATM
    move(api, h, sbi, card, "5500")  # pay the card bill

    b = balances(api, h)
    assert b["SBI Savings"]["balance"] == "119500.00"  # 50000 + 80000 - 5000 - 5500
    assert b["Cash at home"]["balance"] == "6650.00"  # 2000 - 350 + 5000
    assert b["HDFC Card"]["due"] == "0.00"  # 1500 + 4000 - 5500
    assert b["HDFC Card"]["available_credit"] == "100000.00"

    s = api.get(f"{base(h)}/accounts/summary").data
    assert s["money_you_have"] == "126150.00" and s["card_dues"] == "0.00"

    # Transfers are moving your own money: income/expense totals only see entries.
    totals = api.get(f"{base(h)}/dashboard/summary").data
    assert totals["income"] != totals_before["income"]
    assert str(totals["expense"]) == "4450.00"


@db
def test_statement_running_balance_and_void(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    sbi = account(api, h, "SBI", opening="1000")
    cash = account(api, h, "Cash", "CASH")
    entry(api, h, "income", "500", sbi, "Salary", back=3)
    t = move(api, h, sbi, cash, "300", back=2)
    entry(api, h, "expenses", "200", sbi, "Groceries", back=1)
    st = api.get(f"{base(h)}/accounts/{sbi['id']}/statement").data
    assert st["opening"] == "1000.00" and st["closing"] == "1000.00"
    assert [i["balance_after"] for i in st["items"]] == ["1000.00", "1200.00", "1500.00"]
    assert st["items"][1]["kind"] == "transfer" and st["items"][1]["description"] == "To Cash"
    assert st["money_in"] == "500.00" and st["money_out"] == "500.00"

    later = str(household_today(h) - timedelta(days=1))
    part = api.get(f"{base(h)}/accounts/{sbi['id']}/statement?from={later}").data
    assert part["opening"] == "1200.00" and len(part["items"]) == 1

    assert api.post(f"{base(h)}/account-transfers/{t['id']}/void").status_code == 200
    assert api.post(f"{base(h)}/account-transfers/{t['id']}/void").status_code == 422
    assert balances(api, h)["SBI"]["balance"] == "1300.00"
    assert api.get(f"{base(h)}/account-transfers").data["count"] == 0


@db
def test_rules_archive_delete_and_plan_limit(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    a = account(api, h, "SBI")
    b = account(api, h, "Cash", "CASH")
    url = f"{base(h)}/accounts/{a['id']}"

    dup = api.post(
        f"{base(h)}/accounts",
        {"name": "sbi", "kind": "BANK", "opening_date": "2026-01-01"},
        format="json",
    )
    assert dup.status_code == 400
    bad = api.post(
        f"{base(h)}/accounts",
        {"name": "X", "kind": "BANK", "opening_date": "2026-01-01", "last4": "12345678"},
        format="json",
    )
    assert "last4" in bad.data["error"]["fields"]
    move(api, h, a, a, "1", expect=422)

    entry(api, h, "expenses", "10", a, "Groceries")
    assert api.delete(url).status_code == 422  # has history: archive instead
    assert api.patch(url, {"is_archived": True}, format="json").status_code == 200
    assert [x["name"] for x in api.get(f"{base(h)}/accounts").data] == ["Cash"]
    assert len(api.get(f"{base(h)}/accounts?include_archived=1").data) == 2
    move(api, h, b, a, "1", expect=422)  # archived
    r = api.post(
        f"{base(h)}/expenses",
        {
            "txn_date": str(household_today(h)),
            "amount": "5",
            "category_id": cat(api, h, "Groceries")["id"],
            "account_id": a["id"],
        },
        format="json",
    )
    assert r.status_code == 400
    assert api.delete(f"{base(h)}/accounts/{b['id']}").status_code == 204

    # Free plan: 10 active accounts.
    for i in range(10):
        account(api, h, f"Wallet {i}", "WALLET")
    over = api.post(
        f"{base(h)}/accounts",
        {"name": "One more", "kind": "WALLET", "opening_date": "2026-01-01"},
        format="json",
    )
    assert over.status_code == 422 and over.data["error"]["code"] == "plan_limit"
    assert api.patch(url, {"is_archived": False}, format="json").status_code == 422


@db
def test_permissions_and_isolation(api, alice, bob, alice_household, bob_household):
    h = alice_household
    login(api, alice)
    a = account(api, h, "SBI")
    viewer = make_user("viewer@example.com")
    add_member(household=h, user=viewer, role_code="viewer")
    login(api, viewer)
    assert api.get(f"{base(h)}/accounts").status_code == 200
    assert (
        api.post(
            f"{base(h)}/accounts",
            {"name": "X", "kind": "CASH", "opening_date": "2026-01-01"},
            format="json",
        ).status_code
        == 403
    )
    login(api, bob)
    assert api.get(f"{base(h)}/accounts/{a['id']}").status_code == 404
    # Bob can't attach Alice's account to his own entry.
    r = api.post(
        f"{base(bob_household)}/expenses",
        {
            "txn_date": str(household_today(bob_household)),
            "amount": "5",
            "category_id": cat(api, bob_household, "Groceries")["id"],
            "account_id": a["id"],
        },
        format="json",
    )
    assert r.status_code == 400


@db
def test_ledger_rows_show_and_filter_by_account(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    a = account(api, h, "SBI")
    entry(api, h, "expenses", "10", a, "Groceries")
    entry(api, h, "expenses", "20", None, "Groceries")
    rows = api.get(f"{base(h)}/transactions?account={a['id']}").data["results"]
    assert len(rows) == 1 and rows[0]["account"]["name"] == "SBI"
