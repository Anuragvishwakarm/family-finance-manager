"""
Recurring rules and upcoming items (design 2.14, workflow W7).

Golden rule (brief rule K): generating never creates money. Only a person's
"Confirm" creates the real income or expense entry, exactly once.
"""

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError
from apps.ledger import services as ledger
from apps.ledger.models import FlowClass, Transaction
from apps.notifications.services import keys_by_id, notify_members_with, reminder_stage

from .models import RecurringRule, UpcomingItem
from .schedule import occurrences

AHEAD_DAYS = 35  # upcoming items exist about 35 days ahead
SCHEDULE_FIELDS = {
    "frequency",
    "interval",
    "by_weekday",
    "by_month_day",
    "by_month",
    "start_date",
    "end_date",
}
VIEW_PERM = {"EXPENSE": "expense.view", "INCOME": "income.view"}
ADD_PERM = {"EXPENSE": "expense.add", "INCOME": "income.add"}


def due_dates(rule: RecurringRule, window_from: date, window_to: date) -> list[date]:
    return occurrences(
        frequency=rule.frequency,
        interval=rule.interval,
        start=rule.start_date,
        end=rule.end_date,
        window_from=window_from,
        window_to=window_to,
        by_weekday=rule.by_weekday,
        by_month_day=rule.by_month_day,
        by_month=rule.by_month,
    )


def generate(rule: RecurringRule, today: date) -> int:
    """Create the upcoming items up to 35 days ahead. Safe to run any number of times."""
    if rule.status != RecurringRule.Status.ACTIVE:
        return 0
    start = today if rule.generated_until is None else rule.generated_until + timedelta(days=1)
    until = today + timedelta(days=AHEAD_DAYS)
    if start > until:
        return 0
    rows = [
        UpcomingItem(
            household_id=rule.household_id,
            rule=rule,
            due_date=d,
            expected_amount=rule.amount,
        )
        for d in due_dates(rule, start, until)
    ]
    UpcomingItem.objects.bulk_create(rows, ignore_conflicts=True)  # unique (rule, due_date)
    RecurringRule.objects.filter(pk=rule.pk).update(generated_until=until)
    rule.generated_until = until
    if rule.end_date and rule.end_date <= until:
        _finish_if_done(rule, today)
    return len(rows)


def _finish_if_done(rule: RecurringRule, today: date) -> None:
    """A rule past its end date with nothing left to generate shows as Ended."""
    if rule.end_date and rule.end_date < today:
        rule.status = RecurringRule.Status.ENDED
        RecurringRule.objects.filter(pk=rule.pk).update(status=rule.status)


def generate_all(household, today: date) -> int:
    made = 0
    for rule in RecurringRule.objects.filter(
        household=household, status=RecurringRule.Status.ACTIVE
    ):
        made += generate(rule, today)
    return made


def _drop_future(rule: RecurringRule, today: date) -> None:
    """Forget forecasts after today (they were never money)."""
    UpcomingItem.objects.filter(
        rule=rule, status=UpcomingItem.Status.UPCOMING, due_date__gt=today
    ).delete()


def create(*, request, data: dict, today: date) -> RecurringRule:
    from apps.subscriptions import entitlements

    entitlements.check(request.household, "recurring.max_rules")
    rule = RecurringRule.objects.create(
        household=request.household, created_by=request.user, **data
    )
    audit.record("recurring.created", request=request, entity=rule, changes=_snapshot(rule))
    generate(rule, today)
    return rule


def update(*, request, rule: RecurringRule, data: dict, version, today: date) -> RecurringRule:
    if version is not None and version != rule.version:
        raise ledger.Conflict()
    if rule.status == RecurringRule.Status.ENDED:
        raise BusinessRuleError("This repeating payment has ended.", "rule_ended")
    changes = audit.diff(rule, data)
    for field, value in data.items():
        setattr(rule, field, value)
    rule.version += 1
    rule.save()
    if SCHEDULE_FIELDS & set(data):
        # New timetable: rebuild the forecast from today.
        _drop_future(rule, today)
        rule.generated_until = today - timedelta(days=1) if rule.generated_until else None
        RecurringRule.objects.filter(pk=rule.pk).update(generated_until=rule.generated_until)
        generate(rule, today)
    if "amount" in data:
        UpcomingItem.objects.filter(rule=rule, status=UpcomingItem.Status.UPCOMING).update(
            expected_amount=rule.amount
        )
    audit.record("recurring.updated", request=request, entity=rule, changes=changes)
    return rule


def pause(*, request, rule: RecurringRule, today: date) -> RecurringRule:
    if rule.status != RecurringRule.Status.ACTIVE:
        raise BusinessRuleError("Only an active repeating payment can be paused.", "not_active")
    rule.status = RecurringRule.Status.PAUSED
    rule.version += 1
    rule.save(update_fields=["status", "version", "updated_at"])
    _drop_future(rule, today)  # today's item (if any) stays until confirmed or skipped
    audit.record("recurring.paused", request=request, entity=rule)
    return rule


def resume(*, request, rule: RecurringRule, today: date) -> RecurringRule:
    if rule.status != RecurringRule.Status.PAUSED:
        raise BusinessRuleError("This repeating payment is not paused.", "not_paused")
    rule.status = RecurringRule.Status.ACTIVE
    # Nothing is created for the paused days: start again from today (TC-REC-04).
    rule.generated_until = today - timedelta(days=1)
    rule.version += 1
    rule.save(update_fields=["status", "generated_until", "version", "updated_at"])
    audit.record("recurring.resumed", request=request, entity=rule)
    generate(rule, today)
    return rule


def end(*, request, rule: RecurringRule, today: date) -> RecurringRule:
    if rule.status == RecurringRule.Status.ENDED:
        raise BusinessRuleError("This repeating payment has already ended.", "rule_ended")
    rule.status = RecurringRule.Status.ENDED
    if rule.end_date is None or rule.end_date > today:
        rule.end_date = max(today, rule.start_date)
    rule.version += 1
    rule.save(update_fields=["status", "end_date", "version", "updated_at"])
    _drop_future(rule, today)
    audit.record("recurring.ended", request=request, entity=rule)
    return rule


def _lock_open(item: UpcomingItem) -> UpcomingItem:
    item = UpcomingItem.objects.select_for_update().select_related("rule").get(pk=item.pk)
    if item.status != UpcomingItem.Status.UPCOMING:
        raise BusinessRuleError(
            f"This item was already {item.get_status_display().lower()}.", "already_done"
        )
    return item


@transaction.atomic
def confirm(
    *, request, item: UpcomingItem, amount=None, txn_date=None, overrides=None
) -> UpcomingItem:
    """Create exactly one real entry (W7). The amount and date can be changed."""
    item = _lock_open(item)
    rule = item.rule
    data = {
        "txn_date": txn_date or item.due_date,
        "amount": amount if amount is not None else item.expected_amount,
        "category": rule.category,
        "subcategory": rule.subcategory,
        "payment_method": rule.payment_method,
        "paid_by_person": rule.paid_by_person,
        "description": rule.description,
        "source_type": Transaction.SourceType.RECURRING,
        "source_id": item.id,
    }
    if rule.target_type == RecurringRule.Target.EXPENSE:
        data["nature"] = rule.nature or rule.category.default_nature
    data.update(overrides or {})
    flow = FlowClass.EXPENSE if rule.target_type == "EXPENSE" else FlowClass.INCOME
    txn = ledger.create(request=request, flow_class=flow, data=data)
    item.status = UpcomingItem.Status.CONFIRMED
    item.transaction = txn
    item.acted_by = request.user
    item.acted_at = timezone.now()
    item.save(update_fields=["status", "transaction", "acted_by", "acted_at", "updated_at"])
    audit.record(
        "recurring.confirmed",
        request=request,
        entity=item,
        changes={"amount": str(data["amount"]), "date": data["txn_date"].isoformat()},
    )
    return item


@transaction.atomic
def skip(*, request, item: UpcomingItem) -> UpcomingItem:
    """Not this time: nothing is created."""
    item = _lock_open(item)
    item.status = UpcomingItem.Status.SKIPPED
    item.acted_by = request.user
    item.acted_at = timezone.now()
    item.save(update_fields=["status", "acted_by", "acted_at", "updated_at"])
    audit.record("recurring.skipped", request=request, entity=item)
    return item


def flag_due(household, today: date) -> None:
    """
    Remind N days before and on the day (W7). Daily rules (milk, newspaper) get
    one grouped reminder per day instead of one per item.
    """
    default_days = getattr(getattr(household, "settings", None), "reminder_days_before", 3)
    items = (
        UpcomingItem.objects.filter(
            household=household,
            status=UpcomingItem.Status.UPCOMING,
            due_date__gte=today,
            due_date__lte=today + timedelta(days=max(default_days, 7)),
        )
        .select_related("rule")
        .order_by("due_date")
    )
    daily: dict[str, list[UpcomingItem]] = {}
    for item in items:
        rule = item.rule
        if rule.frequency == RecurringRule.Frequency.DAILY:
            if item.due_date == today:
                daily.setdefault(rule.target_type, []).append(item)
            continue
        days = default_days if rule.remind_days_before is None else rule.remind_days_before
        if item.due_date > today + timedelta(days=days):
            continue
        stage = reminder_stage(item.due_date, today)
        when = "today" if stage == "today" else f"on {item.due_date:%d %b}"
        notify_members_with(
            household=household,
            permission=("recurring.confirm", VIEW_PERM[rule.target_type]),
            type="recurring.due",
            title=f"{rule.description} is due {when}",
            body=f"₹{item.expected_amount:,.0f}. Confirm it when paid, or skip it.",
            link=f"/recurring?item={item.id}",
            dedupe_key=f"recurring:{item.id}:{stage}",
        )
    for target, group in daily.items():
        names = ", ".join(i.rule.description for i in group[:3])
        more = f" and {len(group) - 3} more" if len(group) > 3 else ""
        notify_members_with(
            household=household,
            permission=("recurring.confirm", VIEW_PERM[target]),
            type="recurring.due",
            title=f"Today's daily items: {names}{more}",
            body="Confirm them when paid, or skip.",
            link="/recurring",
            dedupe_key=f"recurring-daily:{today.isoformat()}:{target}",
        )


def due_alerts_resolved(household, keys: list[str]) -> list[str]:
    """Reminders whose item was confirmed or skipped (or whose daily group is done)."""
    ids = keys_by_id(keys, "recurring")
    still = {
        str(pk)
        for pk in UpcomingItem.objects.filter(
            household=household, pk__in=list(ids), status=UpcomingItem.Status.UPCOMING
        ).values_list("pk", flat=True)
    }
    stale = [k for iid, ks in ids.items() if iid not in still for k in ks]
    for key in keys:
        if key.startswith("recurring-daily:"):
            _, day, target = key.split(":")
            if not UpcomingItem.objects.filter(
                household=household,
                status=UpcomingItem.Status.UPCOMING,
                due_date=day,
                rule__target_type=target,
                rule__frequency=RecurringRule.Frequency.DAILY,
            ).exists():
                stale.append(key)
    return stale


def _snapshot(rule: RecurringRule) -> dict:
    return {
        "description": rule.description,
        "amount": str(rule.amount),
        "frequency": rule.frequency,
        "interval": rule.interval,
        "start_date": rule.start_date.isoformat(),
    }
