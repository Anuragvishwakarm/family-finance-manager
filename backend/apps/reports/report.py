"""
The shape every report takes (design 2.13). The screen, CSV, XLSX and PDF all
render this one object, so the numbers on screen and in a file can never
differ: they come from the same query.
"""

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

Kind = Literal["text", "money", "int", "percent", "date", "month"]
ZERO = Decimal("0.00")


@dataclass
class Column:
    key: str
    label: str
    kind: Kind = "text"


@dataclass
class Section:
    title: str
    columns: list[Column]
    rows: list[dict]
    total: dict | None = None  # same keys as rows; text cells usually "Total"
    note: str = ""


@dataclass
class Figure:
    label: str
    value: object
    kind: Kind = "money"
    hint: str = ""


@dataclass
class Report:
    type: str
    title: str
    start: date
    end: date
    summary: list[Figure] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def row_count(self) -> int:
        return sum(len(s.rows) for s in self.sections)

    def as_json(self) -> dict:
        return plain(
            {
                "type": self.type,
                "title": self.title,
                "from": self.start,
                "to": self.end,
                "summary": [asdict(f) for f in self.summary],
                "sections": [asdict(s) for s in self.sections],
                "notes": self.notes,
                "row_count": self.row_count,
            }
        )


def plain(value):
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value.quantize(Decimal("0.01"))) if value == value else None
    if isinstance(value, date):
        return value.isoformat()
    return value


def percent(part, whole) -> Decimal | None:
    """Share in %, one decimal. None (shown blank) when the whole is 0 (design 2.12)."""
    if not whole:
        return None
    return (Decimal(part) * 100 / Decimal(whole)).quantize(Decimal("0.1"))


# ---- Indian formatting for files ----------------------------------------------


def group_indian(whole: str) -> str:
    """'12345678' -> '1,23,45,678'."""
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr(value, symbol="₹") -> str:
    if value is None:
        return ""
    d = Decimal(value).quantize(Decimal("0.01"))
    sign = "-" if d < 0 else ""
    whole, frac = f"{abs(d):.2f}".split(".")
    return f"{sign}{symbol}{group_indian(whole)}.{frac}"


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def display(value, kind: Kind, symbol="₹") -> str:
    """How a cell reads in a PDF (and on screen)."""
    if value is None or value == "":
        return ""
    if kind == "money":
        return inr(value, symbol)
    if kind == "percent":
        return f"{value}%"
    if kind in ("date", "month") and isinstance(value, str):
        try:
            date.fromisoformat(value)
        except ValueError:
            return value  # a label such as "Total" in a date column
    if kind == "date":
        d = value if isinstance(value, date) else date.fromisoformat(str(value))
        return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    if kind == "month":
        d = value if isinstance(value, date) else date.fromisoformat(str(value))
        return f"{MONTHS[d.month - 1]} {d.year}"
    return str(value)
