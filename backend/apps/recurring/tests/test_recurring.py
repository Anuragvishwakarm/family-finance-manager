"""Repeating payments, the nightly job and reminders (design 2.14, 2.15; TC-REC-01..04)."""

from datetime import date, timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from django.core import mail

from apps.core.tenancy import household_context
from apps.households.models import HouseholdSettings
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.ledger.serializers import household_today
from apps.notifications.jobs import run_all, run_household
from apps.notifications.models import Notification
from apps.recurring import services
from apps.recurring.models import RecurringRule, UpcomingItem
from apps.recurring.schedule import describe, occurrences
from conftest import login, make_user

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def cat(api, h, name, kind="EXPENSE"):
    return next(r for r in api.get(f"{base(h)}/categories?kind={kind}").data if r["name"] == name)


def dates(**kw):
    kw.setdefault("interval", 1)
    kw.setdefault("end", None)
    return occurrences(**kw)


# ---- pure schedule maths ------------------------------------------------------


def test_tc_rec_01_monthly_on_31st_falls_back_to_month_end():
    got = dates(
        frequency="MONTHLY",
        start=date(2028, 1, 31),
        window_from=date(2028, 1, 1),
        window_to=date(2028, 4, 30),
    )
    assert got == [date(2028, 1, 31), date(2028, 2, 29), date(2028, 3, 31), date(2028, 4, 30)]
    got = dates(
        frequency="MONTHLY",
        start=date(2027, 1, 31),
        window_from=date(2027, 2, 1),
        window_to=date(2027, 2, 28),
    )
    assert got == [date(2027, 2, 28)]


def test_each_frequency_interval_and_end_date():
    assert dates(
        frequency="YEARLY",
        start=date(2028, 2, 29),
        window_from=date(2028, 1, 1),
        window_to=date(2030, 12, 31),
    ) == [date(2028, 2, 29), date(2029, 2, 28), date(2030, 2, 28)]
    # every 2 weeks on Monday, starting on a Wednesday
    assert dates(
        frequency="WEEKLY",
        interval=2,
        by_weekday=0,
        start=date(2026, 12, 16),
        window_from=date(2026, 12, 16),
        window_to=date(2027, 1, 20),
    ) == [date(2026, 12, 21), date(2027, 1, 4), date(2027, 1, 18)]
    assert dates(
        frequency="DAILY",
        interval=3,
        start=date(2026, 12, 1),
        end=date(2026, 12, 10),
        window_from=date(2026, 12, 3),
        window_to=date(2027, 1, 31),
    ) == [date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 10)]
    assert dates(
        frequency="MONTHLY",
        interval=2,
        start=date(2026, 1, 15),
        window_from=date(2026, 12, 1),
        window_to=date(2027, 4, 30),
    ) == [date(2027, 1, 15), date(2027, 3, 15)]
    assert describe("MONTHLY", 1, date(2026, 1, 1)) == "Every month on the 1st"
    assert describe("WEEKLY", 2, date(2026, 12, 16), 0) == "Every 2 weeks on Monday"
    assert describe("YEARLY", 1, date(2026, 3, 15)) == "Every year on 15 Mar"


# ---- rules and upcoming items -------------------------------------------------


def fake_request(h, user):
    return SimpleNamespace(household=h, user=user, membership=None, META={}, headers={})


def make_rule(h, user, **kw):
    from apps.catalog.models import Category

    defaults = {
        "target_type": "EXPENSE",
        "description": "Maid salary",
        "amount": D("4000"),
        "frequency": "MONTHLY",
        "by_month_day": 1,
        "start_date": date(2027, 1, 1),
        "category": Category.objects.get(
            household=h, kind="EXPENSE", name="Domestic help", parent__isnull=True
        ),
    }
    defaults.update(kw)
    return RecurringRule.objects.create(household=h, created_by=user, **defaults)


@db
def test_tc_rec_02_03_generation_is_idempotent_and_never_money(alice, alice_household):
    h = alice_household
    today = date(2026, 12, 28)
    with household_context(h.id, user_id=alice.pk):
        rule = make_rule(h, alice)
        services.generate(rule, today)
        rule.generated_until = None  # as if the job ran twice the same night
        services.generate(rule, today)
        services.generate_all(h, today)
        items = list(UpcomingItem.objects.filter(rule=rule))
        assert [i.due_date for i in items] == [date(2027, 1, 1), date(2027, 2, 1)]
        assert all(i.status == "UPCOMING" for i in items)
        assert not Transaction.objects.filter(household=h).exists()  # TC-REC-03


@db
def test_tc_rec_04_pause_two_months_then_resume(alice, alice_household):
    h = alice_household
    with household_context(h.id, user_id=alice.pk):
        rule = make_rule(h, alice)
        req = fake_request(h, alice)
        services.generate(rule, date(2026, 12, 28))
        services.pause(request=req, rule=rule, today=date(2026, 12, 28))
        services.generate_all(h, date(2027, 1, 20))  # nightly job while paused: nothing
        assert not UpcomingItem.objects.filter(rule=rule).exists()
        services.resume(request=req, rule=rule, today=date(2027, 3, 10))
        services.generate_all(h, date(2027, 3, 20))
        due = sorted(UpcomingItem.objects.filter(rule=rule).values_list("due_date", flat=True))
        assert due == [date(2027, 4, 1)]  # nothing for Jan, Feb or early Mar
        # Ending keeps today's item but drops the forecast after it.
        services.end(request=req, rule=rule, today=date(2027, 3, 20))
        assert not UpcomingItem.objects.filter(rule=rule).exists()
        assert RecurringRule.objects.get(pk=rule.pk).status == "ENDED"


@db
def test_end_date_respected(alice, alice_household):
    h = alice_household
    with household_context(h.id, user_id=alice.pk):
        rule = make_rule(h, alice, end_date=date(2027, 1, 15))
        services.generate(rule, date(2026, 12, 28))
        assert list(UpcomingItem.objects.values_list("due_date", flat=True)) == [date(2027, 1, 1)]


def rule_body(api, h, **kw):
    body = {
        "target_type": "EXPENSE",
        "description": "Maid salary",
        "amount": "4000",
        "category_id": cat(api, h, "Domestic help")["id"],
        "frequency": "MONTHLY",
        "by_month_day": household_today(h).day,
        "start_date": household_today(h).isoformat(),
    }
    body.update(kw)
    return body


@db
def test_api_confirm_creates_exactly_one_entry_and_skip_creates_none(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    r = api.post(f"{base(h)}/recurring-rules", rule_body(api, h), format="json")
    assert r.status_code == 201, r.data
    rule = r.data
    assert rule["schedule_text"].startswith("Every month on the") and rule["next_due"]
    items = api.get(f"{base(h)}/upcoming").data
    assert len(items) >= 1 and items[0]["description"] == "Maid salary"
    first = items[0]
    before = api.get(f"{base(h)}/dashboard/summary").data["expense"]

    r = api.post(f"{base(h)}/upcoming/{first['id']}/confirm", {"amount": "4200"}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["status"] == "CONFIRMED" and r.data["transaction_id"]
    again = api.post(f"{base(h)}/upcoming/{first['id']}/confirm", {}, format="json")
    assert again.status_code == 422
    with household_context(h.id):
        txns = Transaction.objects.filter(source_type="RECURRING")
        assert txns.count() == 1 and txns[0].amount == D("4200") and txns[0].nature
    after = api.get(f"{base(h)}/dashboard/summary").data["expense"]
    assert D(after) - D(before) == D("4200")

    # A second rule: skipping creates nothing.
    body = rule_body(api, h, description="Newspaper", amount="300")
    r = api.post(f"{base(h)}/recurring-rules", body, format="json")
    item = next(i for i in api.get(f"{base(h)}/upcoming").data if i["description"] == "Newspaper")
    assert api.post(f"{base(h)}/upcoming/{item['id']}/skip").data["status"] == "SKIPPED"
    with household_context(h.id):
        assert Transaction.objects.filter(source_type="RECURRING").count() == 1

    # Changing the amount updates what is still waiting; pause / resume via the API.
    rid = rule["id"]
    r = api.patch(f"{base(h)}/recurring-rules/{rid}", {"amount": "4500"}, format="json")
    assert r.status_code == 200 and r.data["amount"] == "4500.00"
    assert api.post(f"{base(h)}/recurring-rules/{rid}/pause").data["status"] == "PAUSED"
    assert api.post(f"{base(h)}/recurring-rules/{rid}/pause").status_code == 422
    assert api.post(f"{base(h)}/recurring-rules/{rid}/resume").data["status"] == "ACTIVE"
    assert api.post(f"{base(h)}/recurring-rules/{rid}/end").data["status"] == "ENDED"


@db
def test_api_validation_and_permissions(api, alice, alice_household, bob, bob_household):
    h = alice_household
    login(api, alice)
    salary = cat(api, h, "Salary", "INCOME")
    # An income category on an expense rule is refused.
    r = api.post(
        f"{base(h)}/recurring-rules", rule_body(api, h, category_id=salary["id"]), format="json"
    )
    assert r.status_code == 400
    r = api.post(
        f"{base(h)}/recurring-rules",
        rule_body(api, h, end_date="2020-01-01"),
        format="json",
    )
    assert r.status_code == 400
    r = api.post(
        f"{base(h)}/recurring-rules",
        rule_body(
            api,
            h,
            target_type="INCOME",
            description="Salary",
            amount="85000",
            category_id=salary["id"],
        ),
        format="json",
    )
    assert r.status_code == 201, r.data
    item = api.get(f"{base(h)}/upcoming").data[0]

    member = make_user("member@example.com")
    viewer = make_user("viewer@example.com")
    add_member(household=h, user=member, role_code="member", added_by=alice)
    add_member(household=h, user=viewer, role_code="viewer", added_by=alice)
    login(api, member)
    assert api.get(f"{base(h)}/upcoming").status_code == 200
    assert (
        api.post(f"{base(h)}/recurring-rules", rule_body(api, h), format="json").status_code == 403
    )
    login(api, viewer)
    assert api.get(f"{base(h)}/upcoming").status_code == 403
    assert api.post(f"{base(h)}/upcoming/{item['id']}/skip").status_code == 403
    login(api, bob)  # another household's item is invisible
    assert api.post(f"{base(bob_household)}/upcoming/{item['id']}/skip").status_code == 404
    assert api.post(f"{base(h)}/upcoming/{item['id']}/skip").status_code == 404


# ---- nightly job and reminders -------------------------------------------------


def add_bill_account(api, h, due_day):
    r = api.post(
        f"{base(h)}/bill-accounts",
        {
            "provider_name": "Electricity - BSES",
            "category_id": cat(api, h, "Utilities")["id"],
            "usual_amount": "2345",
            "due_day": due_day,
        },
        format="json",
    )
    assert r.status_code == 201, r.data


def notes(user, h, type=None):
    with household_context(h.id, user_id=user.pk):
        qs = Notification.objects.filter(household=h, user=user)
        if type:
            qs = qs.filter(type=type)
        return list(qs.order_by("created_at"))


@db
def test_nightly_job_reaches_every_household_and_reminds_once(
    api, alice, alice_household, bob, bob_household, django_capture_on_commit_callbacks
):
    h = alice_household
    login(api, alice)
    today = household_today(h)
    due = today + timedelta(days=3)
    add_bill_account(api, h, due.day)
    viewer = make_user("viewer@example.com")
    add_member(household=h, user=viewer, role_code="viewer", added_by=alice)
    no_bills = make_user("nobills@example.com")
    member = add_member(household=h, user=no_bills, role_code="member", added_by=alice)
    with household_context(h.id):
        from apps.households.models import MemberPermissionOverride, Permission

        MemberPermissionOverride.objects.create(
            member=member, permission=Permission.objects.get(code="bill.view"), allowed=False
        )

    with django_capture_on_commit_callbacks(execute=True):
        result = run_all(today)
        run_all(today)  # the job running twice changes nothing
    assert result["households"] >= 2 and result["failed"] == 0
    due_notes = notes(alice, h, "bill.due")
    assert len(due_notes) == 1 and "is due on" in due_notes[0].title
    assert len(notes(viewer, h, "bill.due")) == 1  # viewers have bill.view
    assert notes(no_bills, h, "bill.due") == []  # no bill permission, no bill alert
    # Email: once, and without the amount (privacy default).
    sent = [m for m in mail.outbox if alice.email in m.to and "Bill due soon" in m.subject]
    assert len(sent) == 1
    assert "2,345" not in sent[0].body and "2345" not in sent[0].body
    assert "A bill is due soon." in sent[0].body
    # On the due day there is one more reminder.
    run_household(h.id, due)
    assert len(notes(alice, h, "bill.due")) == 2
    assert notes(alice, h, "bill.due")[-1].title.endswith("is due today")


@db
def test_reminder_timing_preferences_and_amounts_in_email(
    api, alice, alice_household, django_capture_on_commit_callbacks
):
    h = alice_household
    login(api, alice)
    today = household_today(h)
    r = api.post(
        f"{base(h)}/recurring-rules",
        rule_body(
            api,
            h,
            description="Rent",
            amount="25000",
            by_month_day=None,
            frequency="WEEKLY",
            start_date=(today + timedelta(days=5)).isoformat(),
        ),
        format="json",
    )
    assert r.status_code == 201
    run_household(h.id, today)  # 5 days ahead: too early (reminder 3 days before)
    assert notes(alice, h, "recurring.due") == []
    run_household(h.id, today + timedelta(days=2))
    assert len(notes(alice, h, "recurring.due")) == 1

    # Turn the in-app reminder off and email on; let emails show amounts.
    prefs = api.get(f"{base(h)}/notification-preferences").data
    assert {p["type"] for p in prefs} >= {"bill.due", "loan.emi_due", "recurring.due"}
    body = [
        {**p, "in_app": False, "email": True} if p["type"] == "recurring.due" else p for p in prefs
    ]
    r = api.put(f"{base(h)}/notification-preferences", body, format="json")
    assert r.status_code == 200
    assert next(p for p in r.data if p["type"] == "recurring.due")["in_app"] is False
    with household_context(h.id):
        HouseholdSettings.objects.filter(household=h).update(email_amounts_enabled=True)
    with django_capture_on_commit_callbacks(execute=True):
        run_household(h.id, today + timedelta(days=5))  # due day
    assert len(notes(alice, h, "recurring.due")) == 1  # no new in-app alert
    sent = [m for m in mail.outbox if alice.email in m.to]
    assert len(sent) == 1 and "Rent is due today" in sent[0].subject and "25,000" in sent[0].body
    bad = [{"type": "nope", "in_app": True, "email": False}]
    assert api.put(f"{base(h)}/notification-preferences", bad, format="json").status_code == 400

    # Confirming the item clears the earlier reminder from the bell.
    item = api.get(f"{base(h)}/upcoming").data[0]
    api.post(f"{base(h)}/upcoming/{item['id']}/skip")
    assert api.get(f"{base(h)}/notifications").data["unread"] == 0


@db
def test_edit_rules_conflicts_and_upcoming_filters(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    rule = api.post(f"{base(h)}/recurring-rules", rule_body(api, h), format="json").data
    url = f"{base(h)}/recurring-rules/{rule['id']}"

    # Amount-only change re-prices the forecast without rebuilding it.
    r = api.patch(url, {"amount": "4500", "version": rule["version"]}, format="json")
    assert r.status_code == 200, r.data
    items = api.get(f"{base(h)}/upcoming").data
    assert items and all(i["expected_amount"] == "4500.00" for i in items)

    stale = api.patch(url, {"amount": "1", "version": rule["version"]}, format="json")
    assert stale.status_code == 409

    assert api.post(f"{url}/resume").status_code == 422  # not paused
    assert api.get(f"{base(h)}/upcoming?from=bad").status_code == 400
    everything = api.get(f"{base(h)}/upcoming?status=all&from={household_today(h)}").data
    assert len(everything) >= len(items)

    assert api.post(f"{url}/end").status_code == 200
    assert api.post(f"{url}/end").status_code == 422
    assert api.patch(url, {"amount": "10"}, format="json").status_code == 422
    assert api.post(f"{url}/pause").status_code == 422
