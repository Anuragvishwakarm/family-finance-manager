"""
Project rules (design W9). A payment is an EXPENSE row tagged with the project
(and optionally a cost line and a milestone); "actual" always comes from those
rows, so the project page and the category reports can never disagree.
"""

from decimal import Decimal

from django.db.models import Sum

from apps.audit import services as audit
from apps.catalog.models import Category
from apps.households.errors import BusinessRuleError
from apps.ledger import services as ledger
from apps.ledger.models import FlowClass, Transaction

from .models import Project, ProjectCostLine, ProjectMilestone

ZERO = Decimal("0.00")
CLOSED = [Project.Status.COMPLETED, Project.Status.CANCELLED]


def default_category(household_id):
    """Home maintenance (or Housing for households that renamed it)."""
    tops = Category.objects.filter(household_id=household_id, kind="EXPENSE", parent__isnull=True)
    return tops.filter(name="Home maintenance").first() or tops.filter(name="Housing").first()


def payments(project: Project):
    return Transaction.objects.filter(
        household_id=project.household_id, project=project, flow_class=FlowClass.EXPENSE
    )


def _paid(qs, field: str) -> dict:
    return {
        row[field]: row["total"]
        for row in qs.filter(is_void=False)
        .exclude(**{f"{field}__isnull": True})
        .values(field)
        .annotate(total=Sum("amount"))
    }


def summary(project: Project) -> dict:
    """Estimate vs actual, per cost line and per milestone (W9)."""
    rows = payments(project)
    actual = rows.filter(is_void=False).aggregate(t=Sum("amount", default=ZERO))["t"]
    lines = list(project.cost_lines.all())
    milestones = list(project.milestones.all())
    by_line = _paid(rows, "project_cost_line")
    by_ms = _paid(rows, "project_milestone")
    lines_total = sum((line.estimated_amount for line in lines), ZERO)
    estimate = project.estimated_budget or lines_total
    planned = sum((m.planned_amount for m in milestones), ZERO)

    def ms_status(m, paid):
        if paid >= m.planned_amount:
            return "PAID"
        return "PARTIALLY_PAID" if paid > 0 else "PENDING"

    return {
        "estimate": estimate,
        "cost_lines_total": lines_total,
        "actual": actual,
        "remaining": estimate - actual,
        "percent": int(actual * 100 / estimate) if estimate else None,
        "over_budget": bool(estimate) and actual > estimate,
        "payment_count": rows.filter(is_void=False).count(),
        "unassigned": actual - sum(by_line.values(), ZERO),
        "milestones_planned": planned,
        "cost_lines": [
            {
                "id": line.id,
                "line_type": line.line_type,
                "description": line.description,
                "quantity": line.quantity,
                "unit": line.unit,
                "unit_cost": line.unit_cost,
                "estimated_amount": line.estimated_amount,
                "actual": by_line.get(line.id, ZERO),
            }
            for line in lines
        ],
        "milestones": [
            {
                "id": m.id,
                "name": m.name,
                "due_date": m.due_date,
                "planned_amount": m.planned_amount,
                "paid": by_ms.get(m.id, ZERO),
                "status": ms_status(m, by_ms.get(m.id, ZERO)),
            }
            for m in milestones
        ],
    }


def pay(*, request, project: Project, data: dict) -> Transaction:
    if project.status in CLOSED:
        raise BusinessRuleError(
            f"This project is {project.get_status_display().lower()}. Reopen it to add payments.",
            "project_closed",
        )
    line: ProjectCostLine | None = data.get("cost_line")
    milestone: ProjectMilestone | None = data.get("milestone")
    for item in (line, milestone):
        if item is not None and item.project_id != project.id:
            raise BusinessRuleError("That belongs to another project.", "wrong_project")
    category = project.category
    what = line.description if line else milestone.name if milestone else "payment"
    txn = ledger.create(
        request=request,
        flow_class=FlowClass.EXPENSE,
        data={
            "txn_date": data["txn_date"],
            "amount": data["amount"],
            "category": category,
            "subcategory": project.subcategory,
            "payment_method": data.get("payment_method"),
            "paid_by_person": data.get("paid_by_person"),
            "description": data.get("description") or f"{project.name}: {what}",
            "reference_no": data.get("reference_no", ""),
            "nature": category.default_nature,
            "entry_mode": Transaction.EntryMode.DETAILED,
            "source_type": Transaction.SourceType.PROJECT_PAYMENT,
            "project": project,
            "project_cost_line": line,
            "project_milestone": milestone,
        },
    )
    if project.status == Project.Status.PLANNED:
        project.status = Project.Status.IN_PROGRESS
        project.start_date = project.start_date or txn.txn_date
        project.version += 1
        project.save(update_fields=["status", "start_date", "version", "updated_at"])
    audit.record(
        "project.paid",
        request=request,
        entity=project,
        changes={"project": project.name, "amount": str(txn.amount), "for": what},
    )
    return txn


def void_payment(*, request, project: Project, txn: Transaction) -> None:
    if txn.project_id != project.id:
        raise BusinessRuleError("That payment belongs to another project.", "wrong_project")
    if txn.is_void:
        raise BusinessRuleError("This payment is already voided.", "voided")
    ledger.void(request=request, txn=txn, reason="Project payment voided", linked=True)
    audit.record(
        "project.payment_voided",
        request=request,
        entity=project,
        changes={"project": project.name, "amount": str(txn.amount)},
    )
