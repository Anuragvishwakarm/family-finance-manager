"""
Budget progress and alerts (design 10.7).

    actual    = sum of non-void EXPENSE rows in the category and its
                subcategories, dated inside the budget period
    remaining = budget - actual (can be negative)
    % used    = actual / budget * 100

Only EXPENSE rows count: loan principal and family support sent never do.
An overall budget compares with total expenses; without one, the overall
budget is the sum of the lines.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q, Sum

from apps.ledger.calculations import month_end, month_start
from apps.ledger.models import FlowClass, Transaction
from apps.notifications.services import notify_members_with

from .models import Budget, BudgetAlertEvent


def period_end(budget: Budget) -> date:
    if budget.period_type == Budget.PeriodType.MONTH:
        return month_end(budget.period_start)
    return month_start(budget.period_start, -12) - timedelta(days=1)


def _expenses(household_id, start, end):
    return Transaction.objects.filter(
        household_id=household_id,
        flow_class=FlowClass.EXPENSE,
        is_void=False,
        txn_date__gte=start,
        txn_date__lte=end,
    )


def _pct(actual: Decimal, amount: Decimal) -> int:
    # Rounded down, so 79.6% has not yet "reached" 80%.
    return int(actual * 100 // amount) if amount else 0


def status_for(pct: int, thresholds: list[int]) -> str:
    top = max(thresholds or [100])
    warn = min(thresholds or [80])
    if pct >= top:
        return "OVER"
    if pct >= warn:
        return "WARNING"
    return "OK"


def progress(budget: Budget, thresholds: list[int]) -> dict:
    start, end = budget.period_start, period_end(budget)
    rows = _expenses(budget.household_id, start, end)
    total = rows.aggregate(t=Sum("amount"))["t"] or Decimal("0")
    lines = []
    for line in budget.lines.select_related("category").order_by(
        "category__sort_order", "category__name"
    ):
        cat = line.category
        match = Q(subcategory_id=cat.id) if cat.parent_id else Q(category_id=cat.id)
        actual = rows.filter(match).aggregate(t=Sum("amount"))["t"] or Decimal("0")
        pct = _pct(actual, line.amount)
        lines.append(
            {
                "id": line.id,
                "category": {
                    "id": cat.id,
                    "name": cat.name,
                    "parent_id": cat.parent_id,
                    "icon": cat.icon,
                    "colour": cat.colour,
                },
                "amount": line.amount,
                "actual": actual,
                "remaining": line.amount - actual,
                "percent": pct,
                "status": status_for(pct, thresholds),
            }
        )
    overall = budget.overall_amount or sum((x["amount"] for x in lines), Decimal("0"))
    # Without an overall limit, compare the lines with spending in those lines only.
    overall_actual = (
        total if budget.overall_amount else sum((x["actual"] for x in lines), Decimal("0"))
    )
    pct = _pct(overall_actual, overall)
    return {
        "from": start,
        "to": end,
        "overall": {
            "amount": overall,
            "actual": overall_actual,
            "remaining": overall - overall_actual,
            "percent": pct,
            "status": status_for(pct, thresholds),
            "is_sum_of_lines": budget.overall_amount is None,
        },
        "total_expenses": total,
        "lines": lines,
    }


def budgets_covering(household_id, day: date):
    return Budget.objects.filter(household_id=household_id, period_start__lte=day).filter(
        Q(period_type=Budget.PeriodType.MONTH, period_start=month_start(day))
        | Q(period_type=Budget.PeriodType.YEAR, period_start__gt=month_start(day, 12))
    )


def check_alerts(household, days) -> int:
    """
    Fire any threshold that is now crossed and has not fired before. Called
    after every expense write and every budget change.
    """
    from apps.households.models import HouseholdSettings

    settings_row = HouseholdSettings.objects.filter(household_id=household.id).first()
    thresholds = sorted(settings_row.budget_thresholds if settings_row else [80, 100])
    fired = 0
    seen = set()
    for day in days:
        for budget in budgets_covering(household.id, day):
            if budget.id in seen:
                continue
            seen.add(budget.id)
            data = progress(budget, thresholds)
            targets = [(None, "Overall budget", data["overall"])] + [
                (line["id"], line["category"]["name"], line) for line in data["lines"]
            ]
            label = budget_label(budget)
            for line_id, name, figures in targets:
                for threshold in thresholds:
                    if figures["percent"] < threshold:
                        continue
                    _, created = BudgetAlertEvent.objects.get_or_create(
                        household_id=household.id,
                        budget=budget,
                        line_id=line_id,
                        threshold=threshold,
                    )
                    if not created:
                        continue
                    fired += 1
                    notify_members_with(
                        household=household,
                        permission="budget.view",
                        type="budget.threshold",
                        title=f"{name}: {threshold}% of the {label} budget used",
                        body=f"Spent ₹{figures['actual']:,.0f} of ₹{figures['amount']:,.0f}.",
                        link="/budgets",
                        dedupe_key=f"budget:{budget.id}:{line_id or 'overall'}:{threshold}",
                    )
    return fired


def budget_label(budget: Budget) -> str:
    if budget.period_type == Budget.PeriodType.MONTH:
        return budget.period_start.strftime("%B %Y")
    end = period_end(budget)
    if budget.year_basis == Budget.YearBasis.FY:
        return f"FY {budget.period_start.year}-{str(end.year)[2:]}"
    return str(budget.period_start.year)
