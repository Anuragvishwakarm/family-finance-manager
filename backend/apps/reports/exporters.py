"""
Files from a Report (design 2.13): CSV (UTF-8 with BOM, formula-safe), XLSX
(OpenPyXL, Indian number format) and PDF (ReportLab, with a font that has ₹).
"""

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .report import Report, display

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_text(value: str) -> str:
    """Spreadsheet formula injection: '=HYPERLINK(...)' becomes text (TC-RPT-02)."""
    return "'" + value if value.startswith(DANGEROUS) else value


def _header_lines(report: Report, meta: dict) -> list[str]:
    return [
        meta["household"],
        report.title,
        f"Period: {display(report.start, 'date')} to {display(report.end, 'date')}",
        f"Generated {meta['generated']} by {meta['user']}",
    ]


def _cell(value, kind):
    """Raw value for CSV / XLSX: numbers stay numbers so they can be added up."""
    if value is None:
        return ""
    if kind in ("money", "percent") and not isinstance(value, str):
        return Decimal(value)
    if kind in ("date", "month") and not isinstance(value, str):
        return value if isinstance(value, date) else date.fromisoformat(str(value))
    if isinstance(value, str):
        return safe_text(value)
    return value


# ---- CSV -------------------------------------------------------------------------


def to_csv(report: Report, meta: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    for line in _header_lines(report, meta):
        w.writerow([safe_text(line)])
    if report.summary:
        w.writerow([])
        for f in report.summary:
            w.writerow([safe_text(f.label), "" if f.value is None else _cell(f.value, f.kind)])
    for section in report.sections:
        w.writerow([])
        w.writerow([safe_text(section.title)])
        w.writerow([safe_text(c.label) for c in section.columns])
        for row in [*section.rows, *([section.total] if section.total else [])]:
            out = []
            for c in section.columns:
                v = _cell(row.get(c.key), c.kind)
                if isinstance(v, date):
                    v = v.isoformat() if c.kind == "date" else v.strftime("%Y-%m")
                out.append(v)
            w.writerow(out)
    for note in report.notes:
        w.writerow([])
        w.writerow([safe_text(note)])
    return buf.getvalue().encode("utf-8-sig")  # BOM so Excel shows ₹ correctly


# ---- XLSX ------------------------------------------------------------------------

# Lakh / crore grouping (Excel has no built-in Indian format).
INR_FORMAT = '[>=10000000]"₹"##\\,##\\,##\\,##0.00;[>=100000]"₹"##\\,##\\,##0.00;"₹"#,##0.00'
NEG_INR_FORMAT = '"-₹"#,##0.00'


def to_xlsx(report: Report, meta: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = report.title[:31]
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="E6F2F1")
    line = Border(top=Side(style="thin", color="999999"))
    widths: dict[int, int] = {}

    def put(r, c, value, kind="text", font=None):
        cell = ws.cell(row=r, column=c, value=value)
        if kind == "money" and isinstance(value, Decimal):
            cell.number_format = INR_FORMAT if value >= 0 else NEG_INR_FORMAT
        elif kind == "percent" and isinstance(value, Decimal):
            cell.value = value / 100
            cell.number_format = "0.0%"
        elif kind == "date" and isinstance(value, date):
            cell.number_format = "dd mmm yyyy"
        elif kind == "month" and isinstance(value, date):
            cell.number_format = "mmm yyyy"
        if font:
            cell.font = font
        text = display(value, kind) if kind != "text" else str(value or "")
        widths[c] = max(widths.get(c, 8), min(len(text) + 2, 48))
        return cell

    r = 1
    for i, text in enumerate(_header_lines(report, meta)):
        ws.cell(row=r, column=1, value=safe_text(text)).font = Font(
            bold=i < 2, size=14 if i == 1 else 11
        )
        r += 1
    if report.summary:
        r += 1
        for f in report.summary:
            put(r, 1, safe_text(f.label))
            put(r, 2, _cell(f.value, f.kind), f.kind, bold)
            r += 1
    for section in report.sections:
        r += 1
        ws.cell(row=r, column=1, value=safe_text(section.title)).font = Font(bold=True, size=12)
        r += 1
        for c, col in enumerate(section.columns, 1):
            cell = put(r, c, safe_text(col.label), font=bold)
            cell.fill = head_fill
            if col.kind in ("money", "int", "percent"):
                cell.alignment = Alignment(horizontal="right")
        r += 1
        for row in section.rows:
            for c, col in enumerate(section.columns, 1):
                put(r, c, _cell(row.get(col.key), col.kind), col.kind)
            r += 1
        if section.total:
            for c, col in enumerate(section.columns, 1):
                put(r, c, _cell(section.total.get(col.key), col.kind), col.kind, bold).border = line
            r += 1
        if section.note:
            ws.cell(row=r, column=1, value=safe_text(section.note)).font = Font(
                italic=True, color="666666"
            )
            r += 1
    for note in report.notes:
        r += 1
        ws.cell(row=r, column=1, value=safe_text(note)).font = Font(italic=True, color="666666")
    for c, w in widths.items():
        ws.column_dimensions[get_column_letter(c)].width = w
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---- PDF -------------------------------------------------------------------------

FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path(__file__).parent / "fonts"]
_fonts: tuple[str, str, str] | None = None


def _register_fonts() -> tuple[str, str, str]:
    """(regular, bold, rupee symbol). DejaVu has ₹; without it we write 'Rs.'."""
    global _fonts
    if _fonts:
        return _fonts
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for folder in FONT_DIRS:
        regular, bold = folder / "DejaVuSans.ttf", folder / "DejaVuSans-Bold.ttf"
        if regular.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("FFM", str(regular)))
            pdfmetrics.registerFont(TTFont("FFM-Bold", str(bold)))
            _fonts = ("FFM", "FFM-Bold", "₹")
            return _fonts
    _fonts = ("Helvetica", "Helvetica-Bold", "Rs.")
    return _fonts


def to_pdf(report: Report, meta: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    regular, bold, rupee = _register_fonts()
    wide = max((len(s.columns) for s in report.sections), default=0) > 5
    page = landscape(A4) if wide else A4
    teal = colors.HexColor("#0F766E")
    body = ParagraphStyle("b", fontName=regular, fontSize=8.5, leading=11)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=colors.HexColor("#555555"))
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=15, leading=19, textColor=teal)
    h2 = ParagraphStyle("h2", fontName=bold, fontSize=11, leading=14, spaceBefore=8, spaceAfter=4)

    def cell(value, kind):
        text = display(value, kind, rupee)
        return Paragraph(text.replace("&", "&amp;").replace("<", "&lt;"), body)

    story = [
        Paragraph(f"{meta['household']}: {report.title}", h1),
        Paragraph(
            f"{display(report.start, 'date')} to {display(report.end, 'date')} · "
            f"generated {meta['generated']} by {meta['user']}",
            small,
        ),
        Spacer(1, 4 * mm),
    ]
    if report.summary:
        data = [
            [
                Paragraph(f.label, small),
                Paragraph(f"<b>{display(f.value, f.kind, rupee) or '–'}</b>", body),
            ]
            for f in report.summary
        ]
        half = (len(data) + 1) // 2
        left, right = data[:half], data[half:] + [["", ""]] * (half - len(data[half:]))
        grid = [a + b for a, b in zip(left, right, strict=True)]
        t = Table(grid, colWidths=[45 * mm, 40 * mm, 45 * mm, 40 * mm], hAlign="LEFT")
        t.setStyle(
            TableStyle(
                [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
            )
        )
        story += [t, Spacer(1, 2 * mm)]
    usable = page[0] - 30 * mm
    for section in report.sections:
        story.append(Paragraph(section.title, h2))
        cols = section.columns
        weights = [2.4 if c.kind == "text" else 1.2 for c in cols]
        widths = [usable * w / sum(weights) for w in weights]
        rows = [[Paragraph(f"<b>{c.label}</b>", body) for c in cols]]
        rows += [[cell(r.get(c.key), c.kind) for c in cols] for r in section.rows]
        if section.total:
            rows.append(
                [
                    Paragraph(f"<b>{display(section.total.get(c.key), c.kind, rupee)}</b>", body)
                    for c in cols
                ]
            )
        if len(rows) == 1:
            rows.append([Paragraph("Nothing in this period.", small)] + [""] * (len(cols) - 1))
        t = Table(rows, colWidths=widths, repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F2F1")),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, teal),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F7F5")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        for i, c in enumerate(cols):
            if c.kind in ("money", "int", "percent"):
                style.append(("ALIGN", (i, 0), (i, -1), "RIGHT"))
        if section.total:
            style.append(("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black))
        t.setStyle(TableStyle(style))
        # Right-align the Paragraph text in number columns.
        for row in rows:
            for i, c in enumerate(cols):
                if c.kind in ("money", "int", "percent") and isinstance(row[i], Paragraph):
                    row[i].style = ParagraphStyle("r", parent=row[i].style, alignment=2)
        story.append(t)
        if section.note:
            story.append(Paragraph(section.note, small))
    for note in report.notes:
        story += [Spacer(1, 3 * mm), Paragraph(note, small)]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(15 * mm, 9 * mm, f"Family Finance Manager · {meta['household']}")
        canvas.drawRightString(page[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=page,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"{report.title} - {meta['household']}",
        author=meta["user"],
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


FORMATS = {
    "CSV": (to_csv, "text/csv; charset=utf-8", "csv"),
    "XLSX": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "PDF": (to_pdf, "application/pdf", "pdf"),
}


def meta_for(household, user) -> dict:
    from zoneinfo import ZoneInfo

    now = datetime.now(ZoneInfo(household.timezone))
    return {
        "household": household.name,
        "user": user.full_name or user.email,
        "generated": now.strftime(f"%d %b %Y, %I:%M %p {now.tzname()}").lstrip("0"),
    }
