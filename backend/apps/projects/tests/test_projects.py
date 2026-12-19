"""Home projects (design 2.10, W9, TC-PRJ-01)."""

from datetime import timedelta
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


def roof(api, h, **extra):
    body = {
        "name": "Roof waterproofing",
        "project_type": "WATERPROOFING",
        "cost_lines": [
            {
                "line_type": "MATERIAL",
                "description": "Membrane and chemicals",
                "estimated_amount": "50000",
            },
            {
                "line_type": "LABOUR",
                "description": "Labour",
                "quantity": "10",
                "unit": "days",
                "unit_cost": "3000",
            },
            {"line_type": "OTHER", "description": "Transport", "estimated_amount": "5000"},
        ],
        "milestones": [
            {"name": "Advance", "planned_amount": "34000"},
            {"name": "Midway", "planned_amount": "34000"},
            {"name": "On completion", "planned_amount": "17000"},
        ],
        **extra,
    }
    r = api.post(f"{base(h)}/projects", body, format="json")
    assert r.status_code == 201, r.data
    return r.data


def pay(api, h, project, amount, line=None, ms=None, days_ago=0, expect=201):
    body = {"txn_date": str(household_today(h) - timedelta(days=days_ago)), "amount": amount}
    if line is not None:
        body["cost_line_id"] = project["summary"]["cost_lines"][line]["id"]
    if ms is not None:
        body["milestone_id"] = project["summary"]["milestones"][ms]["id"]
    r = api.post(f"{base(h)}/projects/{project['id']}/payments", body, format="json")
    assert r.status_code == expect, r.data
    return r.data


@db
def test_w9_tc_prj_01_estimate_vs_actual_and_category_report(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    p = roof(api, h)
    s = p["summary"]
    assert p["category"] == "Home maintenance" and p["status"] == "PLANNED"
    assert s["estimate"] == "85000.00" and s["cost_lines"][1]["estimated_amount"] == "30000.00"
    p = pay(api, h, p, "30000", line=0, ms=0, days_ago=2)
    p = pay(api, h, p, "20000", line=1, ms=0, days_ago=1)
    p = pay(api, h, p, "4000", line=2)
    s = p["summary"]
    assert p["status"] == "IN_PROGRESS" and p["start_date"]
    assert (s["actual"], s["remaining"], s["percent"]) == ("54000.00", "31000.00", 63)
    assert [line["actual"] for line in s["cost_lines"]] == ["30000.00", "20000.00", "4000.00"]
    assert [m["status"] for m in s["milestones"]] == ["PAID", "PENDING", "PENDING"]
    assert len(p["payments"]) == 3 and s["unassigned"] == "0.00"
    # Each payment is one ordinary expense: once in the category report, never twice.
    month = household_today(h).replace(day=1) - timedelta(days=40)
    dash = api.get(f"{base(h)}/dashboard/summary?from={month}").data
    assert D(dash["expense"]) == D("54000") and dash["expense_count"] == 3
    cats = api.get(f"{base(h)}/dashboard/category-breakdown?from={month}").data
    rows = cats if isinstance(cats, list) else cats.get("categories", cats.get("results"))
    assert [(c["name"], D(str(c["amount"]))) for c in rows] == [("Home maintenance", D("54000"))]
    with household_context(h.id):
        txns = Transaction.objects.filter(project_id=p["id"])
        assert txns.count() == 3 and {t.source_type for t in txns} == {"PROJECT_PAYMENT"}
    t = api.get(f"{base(h)}/expenses/{p['payments'][0]['id']}").data
    assert t["can_edit"] is False


@db
def test_over_budget_void_and_closed_project(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    p = roof(api, h, estimated_budget="60000", cost_lines=[], milestones=[])
    p = pay(api, h, p, "45000")
    p = pay(api, h, p, "20000")
    assert p["summary"]["over_budget"] is True and p["summary"]["remaining"] == "-5000.00"
    void = api.post(f"{base(h)}/projects/{p['id']}/payments/{p['payments'][0]['id']}/void")
    assert void.status_code == 200
    assert void.data["summary"]["actual"] == "45000.00"
    assert void.data["summary"]["over_budget"] is False
    again = api.post(f"{base(h)}/projects/{p['id']}/payments/{p['payments'][0]['id']}/void")
    assert again.status_code == 422
    done = api.patch(f"{base(h)}/projects/{p['id']}", {"status": "COMPLETED"}, format="json")
    assert done.status_code == 200 and done.data["end_date"] == str(household_today(h))
    pay(api, h, done.data, "100", expect=422)


@db
def test_estimate_required_lines_and_milestones_crud(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    r = api.post(
        f"{base(h)}/projects", {"name": "Sofa", "project_type": "FURNITURE"}, format="json"
    )
    assert r.status_code == 400 and "estimated_budget" in r.data["error"]["fields"]
    p = roof(api, h)
    pid = p["id"]
    r = api.post(
        f"{base(h)}/projects/{pid}/cost-lines",
        {"line_type": "OTHER", "description": "Scaffolding", "estimated_amount": "2500"},
        format="json",
    )
    assert r.status_code == 201 and r.data["summary"]["estimate"] == "87500.00"
    line_id = r.data["summary"]["cost_lines"][-1]["id"]
    r = api.patch(
        f"{base(h)}/projects/{pid}/cost-lines/{line_id}",
        {"estimated_amount": "3000"},
        format="json",
    )
    assert r.data["summary"]["estimate"] == "88000.00"
    paid_line = p["summary"]["cost_lines"][0]["id"]
    pay(api, h, p, "1000", line=0)
    assert api.delete(f"{base(h)}/projects/{pid}/cost-lines/{paid_line}").status_code == 422
    r = api.delete(f"{base(h)}/projects/{pid}/cost-lines/{line_id}")
    assert r.status_code == 200 and len(r.data["summary"]["cost_lines"]) == 3
    r = api.post(
        f"{base(h)}/projects/{pid}/milestones",
        {"name": "Final check", "planned_amount": "1"},
        format="json",
    )
    assert r.status_code == 201 and len(r.data["summary"]["milestones"]) == 4
    # A cost line from another project is refused.
    other = roof(api, h, name="Kitchen")
    r = api.post(
        f"{base(h)}/projects/{pid}/payments",
        {
            "txn_date": str(household_today(h)),
            "amount": "10",
            "cost_line_id": other["summary"]["cost_lines"][0]["id"],
        },
        format="json",
    )
    assert r.status_code == 400
    assert len(api.get(f"{base(h)}/projects?status=active").data) == 2


@db
def test_contractors(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    c = api.post(f"{base(h)}/contractors", {"name": "Ramesh", "trade": "Mason"}, format="json")
    assert c.status_code == 201
    dup = api.post(f"{base(h)}/contractors", {"name": "ramesh"}, format="json")
    assert dup.status_code == 400
    p = roof(api, h, contractor_id=c.data["id"])
    assert p["contractor_name"] == "Ramesh"


@db
def test_project_permissions_and_isolation(api, alice, bob, alice_household, bob_household):
    viewer, member = make_user("viewer@example.com"), make_user("member@example.com")
    add_member(household=alice_household, user=viewer, role_code="viewer", added_by=alice)
    add_member(household=alice_household, user=member, role_code="member", added_by=alice)
    login(api, alice)
    p = roof(api, alice_household)
    for who in (viewer, member):
        login(api, who)
        assert api.get(f"{base(alice_household)}/projects/{p['id']}").status_code == 200
        pay(api, alice_household, p, "100", expect=403)
    login(api, bob)
    assert api.get(f"{base(alice_household)}/projects").status_code == 404
    assert api.get(f"{base(bob_household)}/projects/{p['id']}").status_code == 404
