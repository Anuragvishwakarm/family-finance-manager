"""
When does a rule fall due? Pure date maths, no database, easy to test.

* Monthly on the 31st falls back to the last day of shorter months
  (28/29 Feb, 30 Apr), as the design asks (TC-REC-01).
* Yearly on 29 Feb falls back to 28 Feb in other years.
* "Every 2 months" counts from the start date's month.
"""

from calendar import monthrange
from datetime import date, timedelta


def _clamp(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, monthrange(year, month)[1]))


def occurrences(
    *,
    frequency: str,
    interval: int,
    start: date,
    end: date | None,
    window_from: date,
    window_to: date,
    by_weekday: int | None = None,
    by_month_day: int | None = None,
    by_month: int | None = None,
) -> list[date]:
    """Every due date of the rule between window_from and window_to (both included)."""
    interval = max(1, interval)
    last = min(window_to, end) if end else window_to
    lo = max(window_from, start)
    if lo > last:
        return []
    out: list[date] = []

    if frequency == "DAILY":
        skip = max(0, (lo - start).days)
        k = -(-skip // interval)  # ceil
        d = start + timedelta(days=k * interval)
        while d <= last:
            out.append(d)
            d += timedelta(days=interval)
        return out

    if frequency == "WEEKLY":
        weekday = start.weekday() if by_weekday is None else by_weekday
        first = start + timedelta(days=(weekday - start.weekday()) % 7)
        step = 7 * interval
        skip = max(0, (lo - first).days)
        d = first + timedelta(days=-(-skip // step) * step)
        while d <= last:
            out.append(d)
            d += timedelta(days=step)
        return out

    if frequency == "MONTHLY":
        day = by_month_day or start.day
        base = start.year * 12 + start.month - 1
        k = max(0, ((lo.year * 12 + lo.month - 1) - base) // interval - 1)
        while True:
            index = base + k * interval
            d = _clamp(index // 12, index % 12 + 1, day)
            if d > last:
                return out
            if d >= lo:
                out.append(d)
            k += 1

    if frequency == "YEARLY":
        month = by_month or start.month
        day = by_month_day or start.day
        k = max(0, (lo.year - start.year) // interval - 1)
        while True:
            d = _clamp(start.year + k * interval, month, day)
            if d > last:
                return out
            if d >= lo:
                out.append(d)
            k += 1

    raise ValueError(f"Unknown frequency {frequency}")


def describe(
    frequency: str, interval: int, start: date, by_weekday=None, by_month_day=None, by_month=None
) -> str:
    """'Every month on the 1st', 'Every 2 weeks on Monday', 'Every year on 15 Mar'."""
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    def nth(n: int) -> str:
        suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{n}{suffix}"

    unit = {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}[frequency]
    every = f"Every {unit}" if interval == 1 else f"Every {interval} {unit}s"
    if frequency == "DAILY":
        return "Every day" if interval == 1 else every
    if frequency == "WEEKLY":
        return f"{every} on {days[start.weekday() if by_weekday is None else by_weekday]}"
    if frequency == "MONTHLY":
        return f"{every} on the {nth(by_month_day or start.day)}"
    return f"{every} on {by_month_day or start.day} {months[(by_month or start.month) - 1]}"
