"""Reports and exports (design 2.12, 2.13, part 10; TC-RPT-01..03, TC-FS-12)."""

import csv
import io
from datetime import date
from decimal import Decimal as D

import pytest
from django.core import signing
from openpyxl import load_workbook

from apps.core.tenancy import household_context
from apps.households.services import add_member
from apps.ledger.models import DIRECTION, Transaction
from apps.reports import services
from conftest import login, make_user

db = pytest.mark.django_db
NOV = {"from": "2026-11-01", "to": "2026-11-30"}


def base(h):
    return f"/api/v1/households/{h.id}"


def cat(api, h, name, kind="EXPENSE"):
    return next(r for r in api.get(f"{base(h)}/categories?kind={kind}").data if r["name"] == name)


def post(api, h, kind, amount, name, day="2026-11-10", **extra):
    k = "INCOME" if kind == "income" else "EXPENSE"
    body = {"txn_date": day, "amount": amount, "category_id": cat(api, h, name, k)["id"], **extra}
    r = api.post(f"{base(h)}/{kind}", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def raw(h, user, flow, amount, day="2026-11-05", **extra):
    """Rows other modules post (loan principal, family support)."""
    with household_context(h.id):
        return Transaction.objects.create(
            household=h,
            created_by=user,
            flow_class=flow,
            direction=DIRECTION[flow],
            txn_date=date.fromisoformat(day),
            amount=D(amount),
            **extra,
        )


@pytest.fixture
def worked(api, alice, alice_household):
    """Design part 10.2 worked example: Rahul's Bengaluru household, one month."""
    h = alice_household
    login(api, alice)
    post(api, h, "income", "80000", "Salary", "2026-11-01")
    post(api, h, "expenses", "27500", "Groceries", "2026-11-12", description='=HYPERLINK("x")')
    post(api, h, "expenses", "7500", "Loan interest", "2026-11-05")
    raw(h, alice, "LOAN_PRINCIPAL", "1497.26")
    raw(h, alice, "SUPPORT_OUT", "10000", "2026-11-20")
    return h


def report(api, h, key, **params):
    q = "&".join(f"{k}={v}" for k, v in {**NOV, **params}.items())
    r = api.get(f"{base(h)}/reports/{key}?{q}")
    assert r.status_code == 200, r.data
    return r.data


def figures(rep):
    return {f["label"]: f["value"] for f in rep["summary"]}


@db
def test_worked_example_and_tc_rpt_01_monthly_equals_dashboard(api, worked):
    h = worked
    rep = report(api, h, "monthly")
    f = figures(rep)
    assert (f["Income"], f["Expenses"], f["Net savings"]) == ("80000.00", "35000.00", "33502.74")
    assert f["Savings %"] == "41.90" and f["Loan principal repaid"] == "1497.26"
    assert f["Money sent to family"] == "10000.00"
    dash = api.get(f"{base(h)}/dashboard/summary?from=2026-11-01&to=2026-11-30").data
    assert D(str(dash["net_savings"])) == D(f["Net savings"])
    assert D(str(dash["expense"])) == D(f["Expenses"])
    cats = rep["sections"][0]
    assert [r["category"] for r in cats["rows"]] == ["Groceries", "Loan interest"]
    assert cats["total"]["amount"] == "35000.00"


@db
def test_savings_cash_flow_and_blank_rate(api, worked, alice):
    h = worked
    raw(h, alice, "LOAN_RECEIVED", "50000", "2026-11-25")
    s = report(api, h, "savings", **{"from": "2026-10-01"})
    oct_, nov = s["sections"][0]["rows"]
    assert oct_["rate"] is None and nov["rate"] == "41.90"  # blank, not 0, when nothing came in
    assert s["sections"][0]["total"]["net"] == "33502.74"  # borrowed money is not savings
    cf = report(api, h, "cash-flow", opening="100000")
    lines = {r["line"]: r["amount"] for r in cf["sections"][0]["rows"]}
    assert lines["Loan money received"] == "50000.00"
    assert lines["Total money out"] == "-46497.26"
    assert cf["sections"][0]["total"]["amount"] == "183502.74"  # 1,00,000 + 1,30,000 − 46,497.26
    y = report(api, h, "yearly", **{"from": "2026-04-01", "to": "2027-03-31"})
    assert len(y["sections"][0]["rows"]) == 12 and y["sections"][0]["total"]["net"] == "33502.74"


@db
def test_category_member_nature_daily_and_listing(api, worked):
    h = worked
    post(api, h, "expenses", "500", "Groceries", "2026-11-13", nature="EXTRA")
    c = report(api, h, "category")
    assert c["sections"][0]["rows"][0]["category"] == "Groceries"
    assert figures(c)["Total expenses"] == "35500.00"
    inc = report(api, h, "category", flow="income")
    assert inc["title"] == "Income by category" and figures(inc)["Total income"] == "80000.00"
    n = figures(report(api, h, "nature"))
    assert (n["Regular"], n["Extra"]) == ("35000.00", "500.00")
    m = report(api, h, "member")
    assert m["sections"][0]["rows"][0]["person"] == "Family (not set)"
    d = report(api, h, "daily")
    assert [r["date"] for r in d["sections"][0]["rows"]][:2] == ["2026-11-01", "2026-11-05"]
    e = report(api, h, "expense")
    assert len(e["sections"][0]["rows"]) == 3 and e["sections"][0]["total"]["amount"] == "35500.00"
    r = api.get(f"{base(h)}/reports/daily?from=2026-01-01&to=2026-11-30")
    assert r.status_code == 400


@db
def test_tc_fs_10_support_report_by_month_vs_date(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    son = api.post(
        f"{base(h)}/support/contributors", {"name": "Arjun", "relationship": "SON"}, format="json"
    ).data
    us = api.post(
        f"{base(h)}/support/contributors", {"name": "Rahul", "relationship": "OTHER"}, format="json"
    ).data
    # Design example: sent on 2 Jan for December.
    t = api.post(
        f"{base(h)}/support/transfers",
        {
            "direction": "INBOUND",
            "sender_id": son["id"],
            "receiver_id": us["id"],
            "amount": "30000",
            "transfer_date": "2026-01-02",
            "applicable_month": "2025-12-01",
            "method": "UPI",
            "received_on": "2026-01-02",
        },
        format="json",
    )
    assert t.status_code == 201, t.data
    q = {"from": "2025-12-01", "to": "2026-01-31"}
    by_month = report(api, h, "support-monthly", **q)["sections"][0]["rows"]
    by_date = report(api, h, "support-monthly", by="date", **q)["sections"][0]["rows"]
    assert [r["received"] for r in by_month] == ["30000.00", "0.00"]
    assert [r["received"] for r in by_date] == ["0.00", "30000.00"]
    sender = report(api, h, "support-by-sender", **q)["sections"][0]["rows"][0]
    assert (sender["person"], sender["received"]) == ("Arjun", "30000.00")
    yearly = report(api, h, "support-yearly", **q)["sections"][0]["rows"]
    assert yearly == [
        {
            "year": "FY 2025-26",
            "received": "30000.00",
            "sent": "0.00",
            "internal": "0.00",
            "pending": "0.00",
        }
    ]


@db
def test_exports_csv_xlsx_pdf_match_screen(api, worked):
    h = worked
    screen = report(api, h, "monthly")
    out = {}
    for fmt in ("CSV", "XLSX", "PDF"):
        r = api.post(
            f"{base(h)}/exports", {"report_type": "monthly", "format": fmt, **NOV}, format="json"
        )
        assert r.status_code == 201, r.data
        assert r.data["status"] == "DONE" and r.data["download_url"].startswith(
            "/api/v1/downloads/"
        )
        api.credentials()  # the signed link works without a login
        f = api.get(r.data["download_url"])
        assert f.status_code == 200, f.content[:200]
        out[fmt] = f.content
        login(api, worked_user(h))
    text = out["CSV"].decode("utf-8")
    assert text.startswith("\ufeff")  # BOM so Excel shows ₹
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert ["Net savings", "33502.74"] in rows
    wb = load_workbook(io.BytesIO(out["XLSX"]))
    values = [c.value for row in wb.active.iter_rows() for c in row if c.value is not None]
    assert D("35000.00") in [D(str(v)) for v in values if isinstance(v, int | float | D)]
    assert out["PDF"].startswith(b"%PDF")
    assert screen["sections"][0]["total"]["amount"] == "35000.00"
    jobs = api.get(f"{base(h)}/exports").data
    assert len(jobs) == 3 and {j["format"] for j in jobs} == {"CSV", "XLSX", "PDF"}


def worked_user(h):
    from apps.accounts.models import User

    return User.objects.get(email="alice@example.com")


@db
def test_tc_rpt_02_formula_injection_in_csv(api, worked):
    h = worked
    r = api.post(
        f"{base(h)}/exports", {"report_type": "expense", "format": "CSV", **NOV}, format="json"
    )
    text = api.get(r.data["download_url"]).content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text and ",=HYPERLINK" not in text


@db
def test_large_export_runs_in_background_and_notifies(
    api, worked, monkeypatch, django_capture_on_commit_callbacks
):
    h = worked
    monkeypatch.setattr(services, "LARGE", 1)
    with django_capture_on_commit_callbacks(execute=True):
        r = api.post(
            f"{base(h)}/exports", {"report_type": "expense", "format": "XLSX", **NOV}, format="json"
        )
    assert r.status_code == 202 and r.data["status"] == "QUEUED"
    job = api.get(f"{base(h)}/exports/{r.data['id']}").data
    assert job["status"] == "DONE", job
    assert job["download_url"]
    notes = api.get(f"{base(h)}/notifications").data
    assert "is ready" in notes["results"][0]["title"]


@db
def test_permissions_isolation_and_link_rules(api, worked, alice, bob, bob_household):
    h = worked
    viewer = make_user("viewer@example.com")
    add_member(household=h, user=viewer, role_code="viewer", added_by=alice)
    r = api.post(
        f"{base(h)}/exports", {"report_type": "monthly", "format": "CSV", **NOV}, format="json"
    )
    url, job_id = r.data["download_url"], r.data["id"]
    login(api, viewer)
    assert api.get(f"{base(h)}/reports/monthly").status_code == 200
    assert api.get(f"{base(h)}/reports/loans").status_code == 200
    r = api.post(
        f"{base(h)}/exports", {"report_type": "monthly", "format": "CSV", **NOV}, format="json"
    )
    assert r.status_code == 403  # viewers have report.view but not report.export
    login(api, bob)
    assert api.get(f"{base(h)}/reports/monthly").status_code == 404
    assert api.get(f"{base(bob_household)}/exports/{job_id}").status_code == 404
    # A tampered or expired link is refused.
    assert api.get(url + "x").status_code == 422
    token = url.rsplit("/", 1)[1]
    monkeypatch_loads = signing.loads(token, salt=services.SALT)
    assert monkeypatch_loads["j"] == job_id
    old = services.LINK_SECONDS
    services.LINK_SECONDS = -1
    try:
        assert api.get(url).status_code == 422
    finally:
        services.LINK_SECONDS = old
    assert api.get(f"{base(h)}/reports/nope").status_code == 404
