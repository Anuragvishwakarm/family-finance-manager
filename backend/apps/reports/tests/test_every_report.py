"""Every report type x every format (design part 13: "Every report type x format")."""

import csv
import io
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from apps.ledger.serializers import household_today
from apps.loans.tests.test_loans import add_loan
from apps.loans.tests.test_loans import pay as pay_emi
from apps.projects.tests.test_projects import pay as pay_project
from apps.projects.tests.test_projects import roof
from apps.reports import builders, services
from apps.reports.models import ExportJob
from apps.support.tests.test_support import family, receive, send  # noqa: F401 - fixture
from conftest import login

from .test_reports import base, post

db = pytest.mark.django_db
KEYS = sorted(builders.REGISTRY)


@pytest.fixture
def busy(api, alice, family):  # noqa: F811 - pytest fixture from test_support
    """A household with a bit of everything: income, spending, a loan, a
    project and family support, all inside the last two months."""
    h = family["h"]
    login(api, alice)
    today = household_today(h)
    for back, kind, amount, name in [
        (2, "income", "80000", "Salary"),
        (3, "expenses", "4200", "Groceries"),
        (35, "income", "80000", "Salary"),
        (36, "expenses", "3100", "Groceries"),
    ]:
        post(api, h, kind, amount, name, str(today - timedelta(days=back)))
    loan = add_loan(
        api,
        h,
        first_emi_date=str(today - timedelta(days=20)),
        disbursement_date=str(today - timedelta(days=50)),
    )
    pay_emi(api, h, loan)
    p = roof(api, h)
    pay_project(api, h, p, "20000", line=0, ms=0, days_ago=4)
    t = send(api, family, "son", "us", "15000")
    receive(api, family, t)
    send(api, family, "us", "mother", "5000", direction="OUTBOUND", status="SENT")
    period = {"from": str(today - timedelta(days=60)), "to": str(today)}
    return h, period


def options_for(key):
    spec = builders.REGISTRY[key]
    opts = {}
    if "flow" in spec.options:
        opts["flow"] = "income"
    if "opening" in spec.options:
        opts["opening"] = "1000"
    if "by" in spec.options:
        opts["by"] = "date"
    return opts


@db
@pytest.mark.parametrize("key", KEYS)
def test_every_report_as_json(api, busy, key):
    h, period = busy
    q = "&".join(f"{k}={v}" for k, v in {**period, **options_for(key)}.items())
    r = api.get(f"{base(h)}/reports/{key}?{q}")
    assert r.status_code == 200, r.data
    assert r.data["title"]
    assert "summary" in r.data


@db
@pytest.mark.parametrize("fmt", ["PDF", "XLSX", "CSV"])
@pytest.mark.parametrize("key", KEYS)
def test_every_report_in_every_format(api, busy, key, fmt):
    h, period = busy
    body = {"report_type": key, "format": fmt, **period, "options": options_for(key)}
    r = api.post(f"{base(h)}/exports", body, format="json")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "DONE", r.data
    api.credentials()
    got = api.get(r.data["download_url"])
    assert got.status_code == 200
    data = b"".join(got.streaming_content) if got.streaming else got.content
    if fmt == "PDF":
        assert data.startswith(b"%PDF")
    elif fmt == "XLSX":
        assert load_workbook(io.BytesIO(data)).active.max_row >= 1
    else:
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        assert rows


@db
def test_large_export_runs_in_worker_and_notifies(
    api, busy, monkeypatch, django_capture_on_commit_callbacks
):
    h, period = busy
    monkeypatch.setattr(services, "LARGE", 0)
    body = {"report_type": "expense", "format": "CSV", **period}
    with django_capture_on_commit_callbacks(execute=True):
        r = api.post(f"{base(h)}/exports", body, format="json")
    assert r.status_code == 202, r.data
    got = api.get(f"{base(h)}/exports/{r.data['id']}")
    assert got.data["status"] == "DONE"
    bell = api.get(f"{base(h)}/notifications")
    assert any(n["type"] == "export.ready" for n in bell.data["results"])


@db
def test_failed_worker_export_is_marked_and_explained(
    api, busy, monkeypatch, django_capture_on_commit_callbacks
):
    h, period = busy
    monkeypatch.setattr(services, "LARGE", 0)

    def boom(job, ctx):
        raise RuntimeError("disk full")

    monkeypatch.setattr(services, "render", boom)
    body = {"report_type": "expense", "format": "CSV", **period}
    with django_capture_on_commit_callbacks(execute=True):
        r = api.post(f"{base(h)}/exports", body, format="json")
    got = api.get(f"{base(h)}/exports/{r.data['id']}")
    assert got.data["status"] == ExportJob.Status.FAILED
    assert "disk full" in got.data["error"]


@db
def test_report_errors(api, busy):
    h, _ = busy
    assert api.get(f"{base(h)}/reports/nope").status_code == 404
    bad = api.get(f"{base(h)}/reports/monthly?from=18-12-2026")
    assert bad.status_code == 400
    long = api.get(f"{base(h)}/reports/daily?from=2025-01-01&to=2026-12-01")
    assert long.status_code == 400
    catalog = api.get(f"{base(h)}/reports")
    assert {c["key"] for c in catalog.data} == set(KEYS)
