"""
Every report (design 2.12, 2.13, part 10). Each builder takes the context
(household, user, membership), a date range and options, and returns a
Report. Money from the ledger always comes through `visible_transactions`, so
a report never shows a row its reader could not see on screen, and through
the same totals as the dashboard (TC-RPT-01).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth

from apps.ledger import calculations
from apps.ledger.access import visible_transactions
from apps.ledger.calculations import month_end, month_start
from apps.ledger.models import FlowClass, Transaction

from .report import ZERO, Column, Figure, Report, Section, percent

IN, EX = FlowClass.INCOME, FlowClass.EXPENSE
S_IN, S_OUT = FlowClass.SUPPORT_IN, FlowClass.SUPPORT_OUT
PRIN, L_IN = FlowClass.LOAN_PRINCIPAL, FlowClass.LOAN_RECEIVED


class ReportError(ValueError):
    pass


@dataclass
class Spec:
    key: str
    title: str
    group: str
    description: str
    permissions: tuple[str, ...]
    build: object
    options: tuple[str, ...] = ()


def _sum(flow):
    return Sum("amount", filter=Q(flow_class=flow), default=ZERO)


def _rows(ctx, start, end, flows=None):
    return visible_transactions(ctx, flows).filter(
        is_void=False, txn_date__gte=start, txn_date__lte=end
    )


def _months(start: date, end: date) -> list[date]:
    out, m = [], month_start(start)
    while m <= end:
        out.append(m)
        m = month_start(m, -1)
    return out


def _money_figures(t: dict) -> list[Figure]:
    inflow = t["income"] + t["support_in"]
    return [
        Figure("Income", t["income"]),
        Figure("Expenses", t["expense"]),
        Figure(
            "Net savings", t["net_savings"], hint="Income and family money in, minus all money out"
        ),
        Figure("Savings %", percent(t["net_savings"], inflow), "percent"),
        Figure("Regular expenses", t["regular"]),
        Figure("Extra expenses", t["extra"]),
        Figure("Money received from family", t["support_in"]),
        Figure("Money sent to family", t["support_out"]),
        Figure("Loan principal repaid", t["debt_reduced"], hint="Debt reduced, not an expense"),
    ]


def _by_category(qs, flow) -> list[dict]:
    rows = (
        qs.filter(flow_class=flow)
        .values("category__name")
        .annotate(amount=Sum("amount"), count=Count("id"))
        .order_by("-amount")
    )
    total = sum((r["amount"] for r in rows), ZERO)
    return [
        {
            "category": r["category__name"] or "Other",
            "count": r["count"],
            "amount": r["amount"],
            "share": percent(r["amount"], total),
        }
        for r in rows
    ]


CAT_COLUMNS = [
    Column("category", "Category"),
    Column("count", "Entries", "int"),
    Column("amount", "Amount", "money"),
    Column("share", "Share", "percent"),
]


def _cat_total(rows):
    return {
        "category": "Total",
        "count": sum(r["count"] for r in rows),
        "amount": sum((r["amount"] for r in rows), ZERO),
        "share": Decimal("100.0") if rows else None,
    }


# ---- overview ------------------------------------------------------------------


def monthly(ctx, start, end, opts):
    qs = _rows(ctx, start, end)
    t = calculations.totals(visible_transactions(ctx), start, end)
    expenses, income = _by_category(qs, EX), _by_category(qs, IN)
    return Report(
        "monthly",
        "Monthly report",
        start,
        end,
        summary=_money_figures(t),
        sections=[
            Section("Expenses by category", CAT_COLUMNS, expenses, _cat_total(expenses)),
            Section("Income by category", CAT_COLUMNS, income, _cat_total(income)),
        ],
    )


def _per_month(ctx, start, end):
    data = {
        r["m"]: r
        for r in _rows(ctx, start, end)
        .annotate(m=TruncMonth("txn_date"))
        .values("m")
        .annotate(
            income=_sum(IN),
            expense=_sum(EX),
            support_in=_sum(S_IN),
            support_out=_sum(S_OUT),
            principal=_sum(PRIN),
            regular=Sum("amount", filter=Q(flow_class=EX, nature="REGULAR"), default=ZERO),
            extra=Sum("amount", filter=Q(flow_class=EX, nature="EXTRA"), default=ZERO),
        )
    }
    blank = dict.fromkeys(
        ["income", "expense", "support_in", "support_out", "principal", "regular", "extra"], ZERO
    )
    out = []
    for m in _months(start, end):
        r = {**blank, **{k: v for k, v in data.get(m, {}).items() if k != "m"}}
        inflow = r["income"] + r["support_in"]
        outflow = r["expense"] + r["support_out"] + r["principal"]
        out.append(
            {"month": m, **r, "net": inflow - outflow, "rate": percent(inflow - outflow, inflow)}
        )
    return out


def _sum_rows(rows, keys, label_key, label="Total"):
    total = {label_key: label}
    for k in keys:
        total[k] = sum((r[k] for r in rows), ZERO)
    return total


def yearly(ctx, start, end, opts):
    rows = _per_month(ctx, start, end)
    cols = [
        Column("month", "Month", "month"),
        Column("income", "Income", "money"),
        Column("expense", "Expenses", "money"),
        Column("support_in", "From family", "money"),
        Column("support_out", "To family", "money"),
        Column("principal", "Loan principal", "money"),
        Column("net", "Net savings", "money"),
        Column("rate", "Savings %", "percent"),
    ]
    keys = ["income", "expense", "support_in", "support_out", "principal", "net"]
    total = _sum_rows(rows, keys, "month", None)
    total["month"] = "Total"
    total["rate"] = percent(total["net"], total["income"] + total["support_in"])
    t = calculations.totals(visible_transactions(ctx), start, end)
    return Report(
        "yearly",
        "Yearly report",
        start,
        end,
        summary=_money_figures(t)[:4],
        sections=[Section("Month by month", cols, rows, total)],
    )


def daily(ctx, start, end, opts):
    if (end - start).days > 92:
        raise ReportError("The daily report covers at most 3 months. Choose a shorter period.")
    data = {
        r["d"]: r
        for r in _rows(ctx, start, end, [IN, EX])
        .annotate(d=TruncDay("txn_date"))
        .values("d")
        .annotate(income=_sum(IN), expense=_sum(EX), count=Count("id"))
    }
    rows = []
    day = start
    while day <= end:
        r = data.get(day)
        if r:
            rows.append(
                {
                    "date": day,
                    "count": r["count"],
                    "income": r["income"],
                    "expense": r["expense"],
                    "net": r["income"] - r["expense"],
                }
            )
        day += timedelta(days=1)
    cols = [
        Column("date", "Date", "date"),
        Column("count", "Entries", "int"),
        Column("income", "Income", "money"),
        Column("expense", "Expenses", "money"),
        Column("net", "Income − expenses", "money"),
    ]
    total = _sum_rows(rows, ["income", "expense", "net"], "date")
    total["count"] = sum(r["count"] for r in rows)
    days = (end - start).days + 1
    return Report(
        "daily",
        "Daily report",
        start,
        end,
        summary=[
            Figure("Expenses", total["expense"]),
            Figure("Average a day", (total["expense"] / days).quantize(Decimal("0.01"))),
            Figure("Days with entries", len(rows), "int"),
        ],
        sections=[
            Section("Day by day", cols, rows, total, note="Days with no entries are left out.")
        ],
    )


# ---- money -----------------------------------------------------------------------


def category(ctx, start, end, opts):
    flow = IN if opts.get("flow") == "income" else EX
    qs = _rows(ctx, start, end, [flow])
    total = qs.aggregate(t=Sum("amount", default=ZERO))["t"]
    tops = (
        qs.values("category_id", "category__name")
        .annotate(amount=Sum("amount"), count=Count("id"))
        .order_by("-amount")
    )
    subs = defaultdict(list)
    for r in (
        qs.exclude(subcategory__isnull=True)
        .values("category_id", "subcategory__name")
        .annotate(amount=Sum("amount"), count=Count("id"))
        .order_by("-amount")
    ):
        subs[r["category_id"]].append(r)
    rows = []
    for top in tops:
        rows.append(
            {
                "category": top["category__name"] or "Other",
                "level": 0,
                "count": top["count"],
                "amount": top["amount"],
                "share": percent(top["amount"], total),
            }
        )
        for s in subs[top["category_id"]]:
            rows.append(
                {
                    "category": f"  {s['subcategory__name']}",
                    "level": 1,
                    "count": s["count"],
                    "amount": s["amount"],
                    "share": percent(s["amount"], total),
                }
            )
    top_rows = [r for r in rows if r["level"] == 0]
    word = "Income" if flow == IN else "Expenses"
    return Report(
        "category",
        f"{word} by category",
        start,
        end,
        summary=[
            Figure(f"Total {word.lower()}", total),
            Figure("Categories", len(top_rows), "int"),
        ],
        sections=[
            Section(f"{word} by category and sub-category", CAT_COLUMNS, rows, _cat_total(top_rows))
        ],
    )


def member(ctx, start, end, opts):
    rows = (
        _rows(ctx, start, end, [IN, EX])
        .values("paid_by_person__name")
        .annotate(income=_sum(IN), expense=_sum(EX), count=Count("id"))
        .order_by("-expense")
    )
    out = [
        {
            "person": r["paid_by_person__name"] or "Family (not set)",
            "count": r["count"],
            "income": r["income"],
            "expense": r["expense"],
        }
        for r in rows
    ]
    cols = [
        Column("person", "Person"),
        Column("count", "Entries", "int"),
        Column("income", "Income received", "money"),
        Column("expense", "Expenses paid", "money"),
    ]
    total = _sum_rows(out, ["income", "expense"], "person")
    total["count"] = sum(r["count"] for r in out)
    return Report(
        "member",
        "Member-wise report",
        start,
        end,
        sections=[
            Section(
                "By person",
                cols,
                out,
                total,
                note="Grouped by who paid or received, not who typed the entry.",
            )
        ],
    )


def nature(ctx, start, end, opts):
    qs = _rows(ctx, start, end, [EX])
    rows = (
        qs.values("category__name")
        .annotate(
            regular=Sum("amount", filter=Q(nature="REGULAR"), default=ZERO),
            extra=Sum("amount", filter=Q(nature="EXTRA"), default=ZERO),
            amount=Sum("amount"),
        )
        .order_by("-amount")
    )
    out = [
        {
            "category": r["category__name"] or "Other",
            "regular": r["regular"],
            "extra": r["extra"],
            "amount": r["amount"],
        }
        for r in rows
    ]
    total = _sum_rows(out, ["regular", "extra", "amount"], "category")
    cols = [
        Column("category", "Category"),
        Column("regular", "Regular", "money"),
        Column("extra", "Extra", "money"),
        Column("amount", "Total", "money"),
    ]
    return Report(
        "nature",
        "Regular vs extra expenses",
        start,
        end,
        summary=[
            Figure("Regular", total["regular"], hint="Every month: rent, groceries, bills"),
            Figure("Extra", total["extra"], hint="One-off: repairs, gifts, travel"),
            Figure("Extra share", percent(total["extra"], total["amount"]), "percent"),
        ],
        sections=[Section("By category", cols, out, total)],
    )


def _listing(ctx, start, end, flow, title, who):
    qs = (
        _rows(ctx, start, end, [flow])
        .select_related("category", "subcategory", "payment_method", "paid_by_person")
        .order_by("txn_date", "created_at")
    )
    rows = [
        {
            "date": t.txn_date,
            "category": t.category.name if t.category_id else "",
            "subcategory": t.subcategory.name if t.subcategory_id else "",
            "description": t.description,
            "person": t.paid_by_person.name if t.paid_by_person_id else "",
            "method": t.payment_method.label if t.payment_method_id else "",
            "nature": t.nature.title() if t.nature else "",
            "amount": t.amount,
        }
        for t in qs
    ]
    cols = [
        Column("date", "Date", "date"),
        Column("category", "Category"),
        Column("subcategory", "Sub-category"),
        Column("description", "Description"),
        Column("person", who),
        Column("method", "Method"),
    ]
    if flow == EX:
        cols.append(Column("nature", "Regular / extra"))
    cols.append(Column("amount", "Amount", "money"))
    total = {"date": "Total", "amount": sum((r["amount"] for r in rows), ZERO)}
    return Report(
        title.lower().split()[0],
        title,
        start,
        end,
        summary=[Figure("Total", total["amount"]), Figure("Entries", len(rows), "int")],
        sections=[Section("Entries", cols, rows, total)],
    )


def income(ctx, start, end, opts):
    return _listing(ctx, start, end, IN, "Income entries", "Received by")


def expense(ctx, start, end, opts):
    return _listing(ctx, start, end, EX, "Expense entries", "Paid by")


# ---- savings ---------------------------------------------------------------------


def savings(ctx, start, end, opts):
    rows = _per_month(ctx, start, end)
    for r in rows:
        r["inflow"] = r["income"] + r["support_in"]
        r["outflow"] = r["expense"] + r["support_out"] + r["principal"]
    cols = [
        Column("month", "Month", "month"),
        Column("inflow", "Money in", "money"),
        Column("outflow", "Money out", "money"),
        Column("net", "Net savings", "money"),
        Column("rate", "Savings %", "percent"),
        Column("principal", "Loans repaid", "money"),
    ]
    total = _sum_rows(rows, ["inflow", "outflow", "net", "principal"], "month")
    total["rate"] = percent(total["net"], total["inflow"])
    return Report(
        "savings",
        "Savings",
        start,
        end,
        summary=[
            Figure("Net savings", total["net"]),
            Figure("Savings %", total["rate"], "percent", "Of income and family money received"),
            Figure("Loan principal repaid", total["principal"], hint="Also builds wealth"),
        ],
        sections=[Section("Month by month", cols, rows, total)],
        notes=[
            "Money in = income + money received from family. "
            "Money out = expenses + money sent to family + loan principal repaid."
        ],
    )


def cash_flow(ctx, start, end, opts):
    try:
        opening = Decimal(str(opts.get("opening") or "0")).quantize(Decimal("0.01"))
    except ArithmeticError:
        raise ReportError("Opening balance must be a number.") from None
    agg = _rows(ctx, start, end).aggregate(
        income=_sum(IN),
        support_in=_sum(S_IN),
        loan_in=_sum(L_IN),
        expense=_sum(EX),
        support_out=_sum(S_OUT),
        principal=_sum(PRIN),
    )
    money_in = agg["income"] + agg["support_in"] + agg["loan_in"]
    money_out = agg["expense"] + agg["support_out"] + agg["principal"]
    rows = [
        {"line": "Opening balance", "amount": opening},
        {"line": "Income", "amount": agg["income"]},
        {"line": "Money received from family", "amount": agg["support_in"]},
        {"line": "Loan money received", "amount": agg["loan_in"]},
        {"line": "Total money in", "amount": money_in, "strong": True},
        {"line": "Expenses", "amount": -agg["expense"]},
        {"line": "Money sent to family", "amount": -agg["support_out"]},
        {"line": "Loan principal repaid", "amount": -agg["principal"]},
        {"line": "Total money out", "amount": -money_out, "strong": True},
    ]
    closing = opening + money_in - money_out
    return Report(
        "cash-flow",
        "Cash-flow statement",
        start,
        end,
        summary=[
            Figure("Money in", money_in),
            Figure("Money out", money_out),
            Figure("Closing balance", closing, hint="Opening + in − out"),
        ],
        sections=[
            Section(
                "Statement",
                [Column("line", ""), Column("amount", "Amount", "money")],
                rows,
                {"line": "Closing balance", "amount": closing},
            )
        ],
        notes=["Loan money received is in cash flow but never counted as income or savings."],
    )


# ---- loans -----------------------------------------------------------------------


def loans(ctx, start, end, opts):
    from apps.loans.models import Loan, LoanPayment
    from apps.loans.services import snapshot

    paid = {
        r["loan_id"]: r
        for r in LoanPayment.objects.filter(
            household=ctx.household, is_void=False, payment_date__gte=start, payment_date__lte=end
        )
        .values("loan_id")
        .annotate(
            principal=Sum("principal_amount"),
            interest=Sum("interest_amount"),
            charges=Sum("charges_amount"),
            count=Count("id"),
        )
    }
    rows = []
    for loan in Loan.objects.filter(household=ctx.household).order_by(
        "status", "-opening_outstanding"
    ):
        p = paid.get(loan.id, {})
        if loan.status != Loan.Status.ACTIVE and not p:
            continue
        rows.append(
            {
                "loan": str(loan),
                "status": loan.get_status_display(),
                "emi": loan.emi_amount,
                "payments": p.get("count", 0),
                "principal": p.get("principal") or ZERO,
                "interest": (p.get("interest") or ZERO) + (p.get("charges") or ZERO),
                "outstanding": snapshot(loan)["outstanding"],
            }
        )
    cols = [
        Column("loan", "Loan"),
        Column("status", "Status"),
        Column("emi", "EMI", "money"),
        Column("payments", "Payments", "int"),
        Column("principal", "Principal repaid", "money"),
        Column("interest", "Interest + charges", "money"),
        Column("outstanding", "Still owed today", "money"),
    ]
    total = _sum_rows(rows, ["principal", "interest", "outstanding"], "loan")
    total["payments"] = sum(r["payments"] for r in rows)
    return Report(
        "loans",
        "Loans",
        start,
        end,
        summary=[
            Figure(
                "Principal repaid", total["principal"], hint="Useful for tax (home loan principal)"
            ),
            Figure("Interest paid", total["interest"], hint="Counted as an expense"),
            Figure("Still owed today", total["outstanding"]),
        ],
        sections=[Section("Loans", cols, rows, total)],
    )


def emi(ctx, start, end, opts):
    from apps.loans.models import LoanPayment

    qs = (
        LoanPayment.objects.filter(
            household=ctx.household, is_void=False, payment_date__gte=start, payment_date__lte=end
        )
        .select_related("loan", "installment", "payment_method")
        .order_by("payment_date", "created_at")
    )
    rows = [
        {
            "date": p.payment_date,
            "loan": str(p.loan),
            "type": p.get_payment_type_display(),
            "no": p.installment.installment_no if p.installment_id else None,
            "principal": p.principal_amount,
            "interest": p.interest_amount + p.charges_amount,
            "amount": p.amount,
        }
        for p in qs
    ]
    cols = [
        Column("date", "Date", "date"),
        Column("loan", "Loan"),
        Column("type", "Type"),
        Column("no", "EMI no.", "int"),
        Column("principal", "Principal", "money"),
        Column("interest", "Interest + charges", "money"),
        Column("amount", "Paid", "money"),
    ]
    total = _sum_rows(rows, ["principal", "interest", "amount"], "date")
    return Report(
        "emi",
        "EMI payments",
        start,
        end,
        summary=[Figure("Paid", total["amount"]), Figure("Payments", len(rows), "int")],
        sections=[Section("Payments", cols, rows, total)],
    )


# ---- projects ----------------------------------------------------------------------


def projects(ctx, start, end, opts):
    from apps.projects.models import Project
    from apps.projects.services import summary

    in_period = {
        r["project_id"]: r["t"]
        for r in Transaction.objects.filter(
            household=ctx.household,
            flow_class=EX,
            is_void=False,
            project__isnull=False,
            txn_date__gte=start,
            txn_date__lte=end,
        )
        .values("project_id")
        .annotate(t=Sum("amount"))
    }
    rows = []
    for p in Project.objects.filter(household=ctx.household).select_related("contractor"):
        s = summary(p)
        if p.status in ("COMPLETED", "CANCELLED") and p.id not in in_period:
            if not (p.end_date and start <= p.end_date <= end):
                continue
        rows.append(
            {
                "project": p.name,
                "status": p.get_status_display(),
                "contractor": p.contractor.name if p.contractor_id else "",
                "estimate": s["estimate"],
                "period": in_period.get(p.id, ZERO),
                "actual": s["actual"],
                "variance": s["actual"] - s["estimate"],
                "used": percent(s["actual"], s["estimate"]),
            }
        )
    cols = [
        Column("project", "Project"),
        Column("status", "Status"),
        Column("contractor", "Contractor"),
        Column("estimate", "Estimate", "money"),
        Column("period", "Paid in period", "money"),
        Column("actual", "Paid in total", "money"),
        Column("variance", "Over (+) / under (−)", "money"),
        Column("used", "Used", "percent"),
    ]
    total = _sum_rows(rows, ["estimate", "period", "actual", "variance"], "project")
    return Report(
        "projects",
        "Home projects",
        start,
        end,
        summary=[Figure("Paid in period", total["period"]), Figure("Projects", len(rows), "int")],
        sections=[
            Section(
                "Projects",
                cols,
                rows,
                total,
                note="Active projects, and finished ones with payments or an end date "
                "in the period.",
            )
        ],
    )


# ---- family support ----------------------------------------------------------------


def _fy_label(d: date, fy_start: int) -> str:
    if fy_start == 1:
        return str(d.year)
    first = d.year if d.month >= fy_start else d.year - 1
    return f"FY {first}-{str(first + 1)[-2:]}"


def _support_rows(ctx, start, end, key_fn, by_date=False):
    """received / sent / internal / still expected, grouped by key_fn(month)."""
    from apps.support.models import Receipt, Transfer

    rows: dict = defaultdict(
        lambda: dict.fromkeys(["received", "sent", "internal", "pending"], ZERO)
    )
    if by_date:
        for r in (
            Transaction.objects.filter(
                household=ctx.household,
                is_void=False,
                flow_class__in=[S_IN, S_OUT],
                txn_date__gte=start,
                txn_date__lte=end,
            )
            .annotate(m=TruncMonth("txn_date"))
            .values("m", "flow_class")
            .annotate(t=Sum("amount"))
        ):
            rows[key_fn(r["m"])]["received" if r["flow_class"] == S_IN else "sent"] += r["t"]
        for t in Transfer.objects.filter(
            household=ctx.household,
            direction="INTERNAL",
            transfer_date__gte=start,
            transfer_date__lte=end,
        ).exclude(status="CANCELLED"):
            rows[key_fn(month_start(t.transfer_date))]["internal"] += t.amount
        return rows
    first = month_start(start)
    live = Transfer.objects.filter(
        household=ctx.household, applicable_month__gte=first, applicable_month__lte=end
    ).exclude(status="CANCELLED")
    for r in (
        Receipt.objects.filter(
            household=ctx.household,
            is_void=False,
            transfer__direction="INBOUND",
            transfer__applicable_month__gte=first,
            transfer__applicable_month__lte=end,
        )
        .values("transfer__applicable_month")
        .annotate(t=Sum("amount"))
    ):
        rows[key_fn(r["transfer__applicable_month"])]["received"] += r["t"]
    for t in live:
        key = key_fn(t.applicable_month)
        if t.direction == "OUTBOUND" and t.status != "PENDING":
            rows[key]["sent"] += t.amount
        elif t.direction == "INTERNAL":
            rows[key]["internal"] += t.amount
        elif t.direction == "INBOUND":
            rows[key]["pending"] += t.amount - t.amount_received
    return rows


SUPPORT_COLS = [
    Column("received", "Received", "money"),
    Column("pending", "Still expected", "money"),
    Column("sent", "Sent", "money"),
    Column("internal", "Within family here", "money"),
]
SUPPORT_NOTE = (
    "Grouped by the month the money was for. "
    "Within-family transfers are never in income, expenses or savings."
)


def support_monthly(ctx, start, end, opts):
    by_date = opts.get("by") == "date"
    data = _support_rows(ctx, start, end, lambda m: m, by_date)
    rows = [{"month": m, **data[m]} for m in _months(start, end)]
    keys = ["received", "pending", "sent", "internal"]
    total = _sum_rows(rows, keys, "month")
    return Report(
        "support-monthly",
        "Family support by month",
        start,
        end,
        summary=[
            Figure("Received", total["received"]),
            Figure("Sent", total["sent"]),
            Figure("Still expected", total["pending"]),
        ],
        sections=[
            Section(
                "Month by month",
                [Column("month", "Month", "month"), *SUPPORT_COLS],
                rows,
                total,
                note="Grouped by the date money moved." if by_date else SUPPORT_NOTE,
            )
        ],
    )


def support_yearly(ctx, start, end, opts):
    fy = ctx.household.fy_start_month
    data = _support_rows(ctx, start, end, lambda m: _fy_label(m, fy))
    rows = [{"year": k, **v} for k, v in sorted(data.items())]
    total = _sum_rows(rows, ["received", "pending", "sent", "internal"], "year")
    return Report(
        "support-yearly",
        "Family support by year",
        start,
        end,
        summary=[Figure("Received", total["received"]), Figure("Sent", total["sent"])],
        sections=[
            Section(
                "Year by year",
                [Column("year", "Year"), *SUPPORT_COLS],
                rows,
                total,
                note=SUPPORT_NOTE,
            )
        ],
    )


def _by_person(ctx, start, end, side):
    from apps.support.models import Transfer

    first = month_start(start)
    qs = (
        Transfer.objects.filter(
            household=ctx.household, applicable_month__gte=first, applicable_month__lte=end
        )
        .exclude(status="CANCELLED")
        .select_related(side)
    )
    rows: dict = {}
    for t in qs:
        p = getattr(t, side)
        r = rows.setdefault(
            p.id,
            {
                "person": str(p),
                "relationship": p.get_relationship_display(),
                "count": 0,
                "amount": ZERO,
                "received": ZERO,
                "pending": ZERO,
                "sent": ZERO,
                "internal": ZERO,
            },
        )
        r["count"] += 1
        if t.direction == "INBOUND":
            r["amount"] += t.amount
            r["received"] += t.amount_received
            r["pending"] += t.amount - t.amount_received
        elif t.direction == "OUTBOUND":
            if t.status != "PENDING":
                r["sent"] += t.amount
        else:
            r["internal"] += t.amount
    return sorted(rows.values(), key=lambda r: -(r["amount"] + r["sent"] + r["internal"]))


def support_by_sender(ctx, start, end, opts):
    rows = _by_person(ctx, start, end, "sender")
    cols = [
        Column("person", "Sender"),
        Column("relationship", "Relationship"),
        Column("count", "Transfers", "int"),
        Column("amount", "Promised / sent to us", "money"),
        Column("received", "Received", "money"),
        Column("pending", "Still expected", "money"),
        Column("sent", "Sent by us", "money"),
        Column("internal", "Within family here", "money"),
    ]
    total = _sum_rows(rows, ["amount", "received", "pending", "sent", "internal"], "person")
    total["count"] = sum(r["count"] for r in rows)
    return Report(
        "support-by-sender",
        "Family support by sender",
        start,
        end,
        sections=[Section("By sender", cols, rows, total, note=SUPPORT_NOTE)],
    )


def support_by_receiver(ctx, start, end, opts):
    rows = _by_person(ctx, start, end, "receiver")
    cols = [
        Column("person", "Receiver"),
        Column("relationship", "Relationship"),
        Column("count", "Transfers", "int"),
        Column("sent", "Sent", "money"),
        Column("received", "Received by us", "money"),
        Column("pending", "Still expected", "money"),
        Column("internal", "Within family here", "money"),
    ]
    total = _sum_rows(rows, ["sent", "received", "pending", "internal"], "person")
    total["count"] = sum(r["count"] for r in rows)
    return Report(
        "support-by-receiver",
        "Family support by receiver",
        start,
        end,
        sections=[Section("By receiver", cols, rows, total, note=SUPPORT_NOTE)],
    )


LEDGER = ("report.view",)
SPECS = [
    Spec(
        "monthly",
        "Monthly report",
        "Overview",
        "Income, expenses, savings and categories for a month.",
        LEDGER,
        monthly,
    ),
    Spec(
        "yearly",
        "Yearly report",
        "Overview",
        "Month by month for a financial or calendar year.",
        LEDGER,
        yearly,
    ),
    Spec(
        "daily",
        "Daily report",
        "Overview",
        "Income and expenses day by day (up to 3 months).",
        LEDGER,
        daily,
    ),
    Spec(
        "category",
        "By category",
        "Spending",
        "Where the money went, with sub-categories.",
        LEDGER,
        category,
        ("flow",),
    ),
    Spec(
        "nature",
        "Regular vs extra",
        "Spending",
        "Everyday costs against one-off costs.",
        LEDGER,
        nature,
    ),
    Spec("member", "By person", "Spending", "Who paid and who received.", LEDGER, member),
    Spec(
        "expense",
        "Expense entries",
        "Spending",
        "Every expense, one per line.",
        ("report.view", "expense.view"),
        expense,
    ),
    Spec(
        "income",
        "Income entries",
        "Spending",
        "Every income entry, one per line.",
        ("report.view", "income.view"),
        income,
    ),
    Spec(
        "savings",
        "Savings",
        "Savings",
        "Money in, money out and savings % by month.",
        LEDGER,
        savings,
    ),
    Spec(
        "cash-flow",
        "Cash flow",
        "Savings",
        "Opening balance, money in and out, closing balance.",
        LEDGER,
        cash_flow,
        ("opening",),
    ),
    Spec(
        "loans",
        "Loans",
        "Loans",
        "Principal and interest paid, and what is still owed.",
        ("report.view", "loan.view"),
        loans,
    ),
    Spec(
        "emi",
        "EMI payments",
        "Loans",
        "Every EMI and prepayment with its split.",
        ("report.view", "loan.view"),
        emi,
    ),
    Spec(
        "projects",
        "Home projects",
        "Projects",
        "Estimate against paid for each project.",
        ("report.view", "project.view"),
        projects,
    ),
    Spec(
        "support-monthly",
        "Family support by month",
        "Family support",
        "Received, sent and still expected per month.",
        ("report.view", "support.view"),
        support_monthly,
        ("by",),
    ),
    Spec(
        "support-yearly",
        "Family support by year",
        "Family support",
        "Totals per financial year.",
        ("report.view", "support.view"),
        support_yearly,
    ),
    Spec(
        "support-by-sender",
        "By sender",
        "Family support",
        "Who sent how much, and what is still expected.",
        ("report.view", "support.view"),
        support_by_sender,
    ),
    Spec(
        "support-by-receiver",
        "By receiver",
        "Family support",
        "Who received how much from you.",
        ("report.view", "support.view"),
        support_by_receiver,
    ),
]
REGISTRY = {s.key: s for s in SPECS}


def build(ctx, key: str, start: date, end: date, opts: dict) -> Report:
    spec = REGISTRY[key]
    if end < start:
        raise ReportError("The end date is before the start date.")
    if (end - start).days > 366 * 5:
        raise ReportError("Choose a period of at most 5 years.")
    report = spec.build(ctx, start, end, opts)
    report.type = key
    return report


__all__ = ["REGISTRY", "SPECS", "ReportError", "build", "month_end"]
