"""
Writing to the ledger. Every income and expense goes through here, so the
rules (amount limits, same-household checks, audit log) live in one place.
"""

from datetime import timedelta

from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError

from .models import DIRECTION, Transaction

EDITABLE_FIELDS = [
    "txn_date",
    "amount",
    "category",
    "subcategory",
    "payment_method",
    "account",
    "paid_by_person",
    "description",
    "nature",
    "scope",
    "entry_mode",
    "reference_no",
]


def create(*, request, flow_class: str, data: dict) -> Transaction:
    txn = Transaction.objects.create(
        household=request.household,
        created_by=request.user,
        flow_class=flow_class,
        direction=DIRECTION[flow_class],
        **data,
    )
    audit.record(
        f"{flow_class.lower()}.created",
        request=request,
        entity=txn,
        entity_type="transaction",
        changes=_snapshot(txn),
    )
    _after_write(request, txn, [txn.txn_date])
    return txn


def _after_write(request, txn: Transaction, days) -> None:
    """Spending changed: re-check budget alerts for the affected periods."""
    if txn.flow_class == "EXPENSE":
        from apps.budgets.services import check_alerts

        check_alerts(request.household, days)


def _ensure_changeable(txn: Transaction) -> None:
    if txn.is_void:
        raise BusinessRuleError("This entry was voided and can no longer be changed.", "voided")
    if txn.source_type != Transaction.SourceType.MANUAL:
        raise BusinessRuleError(
            "This entry was created by another module. Change it from there.", "linked_entry"
        )


def update(*, request, txn: Transaction, data: dict, version: int | None) -> Transaction:
    _ensure_changeable(txn)
    if version is not None and version != txn.version:
        raise Conflict()
    changes = audit.diff(txn, {k: v for k, v in data.items() if k in EDITABLE_FIELDS})
    if not changes:
        return txn
    old_date = txn.txn_date
    for field, value in data.items():
        setattr(txn, field, value)
    txn.version += 1
    txn.save()
    audit.record(
        f"{txn.flow_class.lower()}.updated",
        request=request,
        entity=txn,
        entity_type="transaction",
        changes=changes,
    )
    _after_write(request, txn, {old_date, txn.txn_date})
    return txn


def void(*, request, txn: Transaction, reason: str, linked: bool = False) -> Transaction:
    """Void a row. `linked=True` is for the module that created it (e.g. a bill payment)."""
    if linked:
        if txn.is_void:
            return txn
    else:
        _ensure_changeable(txn)
    txn.is_void = True
    txn.voided_at = timezone.now()
    txn.voided_by = request.user
    txn.void_reason = reason
    txn.version += 1
    txn.save()
    audit.record(
        f"{txn.flow_class.lower()}.voided",
        request=request,
        entity=txn,
        entity_type="transaction",
        changes={"amount": str(txn.amount), "reason": reason},
    )
    return txn


def probable_duplicates(*, request, flow_class, amount, category, txn_date, reference_no=""):
    """
    Design 1.3: same amount, category and date added by the same person in
    the last 10 minutes, or the same UPI / UTR reference number.
    """
    from django.db.models import Q

    recent = Q(
        amount=amount,
        category=category,
        txn_date=txn_date,
        created_by_id=request.user.pk,
        created_at__gte=timezone.now() - timedelta(minutes=10),
    )
    match = recent | Q(reference_no=reference_no) if reference_no else recent
    return Transaction.objects.filter(
        household=request.household, flow_class=flow_class, is_void=False
    ).filter(match)


def _snapshot(txn: Transaction) -> dict:
    return {
        "date": str(txn.txn_date),
        "amount": str(txn.amount),
        "category": str(txn.category) if txn.category_id else None,
        "description": txn.description,
    }


class Conflict(BusinessRuleError):
    status_code = 409

    def __init__(self):
        super().__init__(
            "Someone else changed this entry while you were editing. Reload and try again.",
            "version_conflict",
        )
