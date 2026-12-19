"""
The shared calculation service (design part 10). The dashboard (and later the
reports) take every number from here, so the same period always shows the
same totals everywhere.

Cash basis: a row counts on its txn_date. Voided rows never count.

    Income       = INCOME rows
    Expenses     = EXPENSE rows
    Net savings  = (INCOME + SUPPORT_IN) - (EXPENSE + SUPPORT_OUT + LOAN_PRINCIPAL)

    Debt reduced = LOAN_PRINCIPAL rows (shown next to net savings: repaying a
                   loan leaves the bank account but builds wealth)

Loan money received (LOAN_RECEIVED) is in neither: borrowed money is not income.
Family support (SUPPORT_IN / SUPPORT_OUT) is cash flow, never income or expense.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth

from .models import FlowClass

ZERO = Value(Decimal("0.00"), output_field=DecimalField(max_digits=16, decimal_places=2))
INFLOWS = [FlowClass.INCOME, FlowClass.SUPPORT_IN]
OUTFLOWS = [FlowClass.EXPENSE, FlowClass.SUPPORT_OUT, FlowClass.LOAN_PRINCIPAL]


def _sum(condition: Q | None = None):
    return Coalesce(Sum("amount", filter=condition), ZERO)


def totals(qs, start: date, end: date) -> dict:
    """qs: the rows this user may see. Returns money totals for [start, end]."""
    rows = qs.filter(is_void=False, txn_date__gte=start, txn_date__lte=end)
    agg = rows.aggregate(
        income=_sum(Q(flow_class=FlowClass.INCOME)),
        expense=_sum(Q(flow_class=FlowClass.EXPENSE)),
        inflow=_sum(Q(flow_class__in=INFLOWS)),
        outflow=_sum(Q(flow_class__in=OUTFLOWS)),
        regular=_sum(Q(flow_class=FlowClass.EXPENSE, nature="REGULAR")),
        extra=_sum(Q(flow_class=FlowClass.EXPENSE, nature="EXTRA")),
        debt_reduced=_sum(Q(flow_class=FlowClass.LOAN_PRINCIPAL)),
        support_in=_sum(Q(flow_class=FlowClass.SUPPORT_IN)),
        support_out=_sum(Q(flow_class=FlowClass.SUPPORT_OUT)),
        income_count=Count("id", filter=Q(flow_class=FlowClass.INCOME)),
        expense_count=Count("id", filter=Q(flow_class=FlowClass.EXPENSE)),
    )
    agg["net_savings"] = agg.pop("inflow") - agg.pop("outflow")
    return agg


def category_breakdown(qs, start: date, end: date, flow_class=FlowClass.EXPENSE) -> list[dict]:
    """Totals per top-level category, biggest first."""
    rows = (
        qs.filter(is_void=False, flow_class=flow_class, txn_date__gte=start, txn_date__lte=end)
        .values("category_id", "category__name", "category__colour", "category__icon")
        .annotate(amount=Sum("amount"), count=Count("id"))
        .order_by("-amount")
    )
    return [
        {
            "category_id": r["category_id"],
            "name": r["category__name"],
            "colour": r["category__colour"],
            "icon": r["category__icon"],
            "amount": r["amount"],
            "count": r["count"],
        }
        for r in rows
    ]


def month_start(d: date, months_back: int = 0) -> date:
    index = d.year * 12 + (d.month - 1) - months_back
    return date(index // 12, index % 12 + 1, 1)


def month_end(d: date) -> date:
    return month_start(d, -1) - timedelta(days=1)


def trend(qs, end: date, months: int) -> list[dict]:
    """Income and expenses per month for the `months` months ending at `end`."""
    first = month_start(end, months - 1)
    data = {
        r["month"]: r
        for r in qs.filter(is_void=False, txn_date__gte=first, txn_date__lte=end)
        .annotate(month=TruncMonth("txn_date"))
        .values("month")
        .annotate(
            income=_sum(Q(flow_class=FlowClass.INCOME)),
            expense=_sum(Q(flow_class=FlowClass.EXPENSE)),
        )
    }
    out = []
    for i in range(months - 1, -1, -1):
        m = month_start(end, i)
        row = data.get(m, {})
        income = row.get("income", Decimal("0.00"))
        expense = row.get("expense", Decimal("0.00"))
        out.append({"month": m, "income": income, "expense": expense})
    return out
