"""
Loan arithmetic (design 10.5). Pure functions on Decimal, no database, so the
numbers can be checked against bank statements in tests.

Reducing balance:  EMI = P·r·(1+r)^n / ((1+r)^n − 1),  r = annual % ÷ 12 ÷ 100
Flat rate:         total interest = P × R/100 × years,  EMI = (P + interest) ÷ n
Every amount is rounded half-up to paise; the last instalment absorbs the
remainder so the closing balance is exactly 0.00.
"""

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

PAISA = Decimal("0.01")
ZERO = Decimal("0.00")
MAX_MONTHS = 600  # 50 years: anything longer means the EMI never repays the loan


def money(x) -> Decimal:
    return Decimal(x).quantize(PAISA, rounding=ROUND_HALF_UP)


def monthly_rate(annual_rate) -> Decimal:
    return Decimal(annual_rate) / Decimal(1200)


def reducing_emi(principal, annual_rate, months: int) -> Decimal:
    p, r = Decimal(principal), monthly_rate(annual_rate)
    if months <= 0:
        raise ValueError("months must be positive")
    if r == 0:
        return money(p / months)
    growth = (1 + r) ** months
    return money(p * r * growth / (growth - 1))


def flat_interest(principal, annual_rate, months: int) -> Decimal:
    return money(Decimal(principal) * Decimal(annual_rate) / 100 * Decimal(months) / 12)


def flat_emi(principal, annual_rate, months: int) -> Decimal:
    return money((Decimal(principal) + flat_interest(principal, annual_rate, months)) / months)


def add_months(start: date, months: int, day: int | None = None) -> date:
    """Same day-of-month `months` later; short months use their last day."""
    index = start.year * 12 + start.month - 1 + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day or start.day, last))


@dataclass
class Row:
    installment_no: int
    due_date: date
    opening_balance: Decimal
    emi_amount: Decimal
    principal_component: Decimal
    interest_component: Decimal
    closing_balance: Decimal


class EmiTooSmall(ValueError):
    """The EMI does not even cover one month's interest."""


TAIL = Decimal("1.00")


def reducing_schedule(
    balance, annual_rate, emi, first_due: date, emi_day: int, start_no: int = 1, months=None
) -> list[Row]:
    """Pay `emi` every month until the balance is zero (fixed EMI, tenure follows).

    With `months`, the EMI was worked out for that many months and the last one
    absorbs the paise lost to rounding. Without it, a leftover of a rupee or
    less is folded into the final EMI instead of becoming an extra instalment.
    """
    bal, r, emi = money(balance), monthly_rate(annual_rate), money(emi)
    rows: list[Row] = []
    while bal > 0:
        if len(rows) >= MAX_MONTHS:
            raise EmiTooSmall("This EMI would take more than 50 years to repay the loan.")
        interest = money(bal * r)
        principal = emi - interest
        if principal <= 0:
            raise EmiTooSmall(
                f"An EMI of ₹{emi:,.2f} does not cover the monthly interest of ₹{interest:,.2f}."
            )
        n = len(rows)
        last = months is not None and n == months - 1
        if principal >= bal or last or bal - principal <= TAIL:
            principal = bal  # last instalment absorbs the rounding remainder
        rows.append(
            Row(
                installment_no=start_no + n,
                due_date=add_months(first_due, n, emi_day),
                opening_balance=bal,
                emi_amount=principal + interest,
                principal_component=principal,
                interest_component=interest,
                closing_balance=bal - principal,
            )
        )
        bal -= principal
    return rows


def flat_schedule(
    principal, annual_rate, months: int, first_due: date, emi_day: int, start_no: int = 1
) -> list[Row]:
    """Interest on the original principal, split equally across instalments."""
    p = money(principal)
    total_interest = flat_interest(p, annual_rate, months)
    each_principal = money(p / months)
    each_interest = money(total_interest / months)
    rows, bal = [], p
    for i in range(months):
        last = i == months - 1
        prin = bal if last else each_principal
        intr = total_interest - each_interest * (months - 1) if last else each_interest
        rows.append(
            Row(
                installment_no=start_no + i,
                due_date=add_months(first_due, i, emi_day),
                opening_balance=bal,
                emi_amount=prin + intr,
                principal_component=prin,
                interest_component=intr,
                closing_balance=bal - prin,
            )
        )
        bal -= prin
    return rows


def effective_annual_rate(principal, emi, months: int) -> Decimal:
    """The reducing-balance rate with the same EMI (shows that flat 10% ≈ 18%)."""
    p, emi = Decimal(principal), Decimal(emi)
    if emi * months <= p:
        return ZERO
    lo, hi = Decimal(0), Decimal(100)
    for _ in range(60):  # bisection on the annual rate
        mid = (lo + hi) / 2
        if reducing_emi(p, mid, months) > emi:
            hi = mid
        else:
            lo = mid
    return lo.quantize(Decimal("0.01"))
