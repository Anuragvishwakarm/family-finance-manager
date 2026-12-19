"""
Family support rules (design 2.11, W10–W12, TC-FS-01..11).

* INBOUND: money counts only when a receipt confirms it arrived. Each receipt
  posts one SUPPORT_IN row on the date it was received.
* OUTBOUND: posts one SUPPORT_OUT row on the transfer date once it is SENT.
  Hearing that it arrived changes the status only.
* INTERNAL: never touches the ledger.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError
from apps.ledger import services as ledger
from apps.ledger.calculations import month_start
from apps.ledger.models import FlowClass, Transaction
from apps.notifications.services import notify_members_with

from .models import Contributor, Receipt, Transfer

ZERO = Decimal("0.00")
D, S = Transfer.Direction, Transfer.Status


class DuplicateReference(BusinessRuleError):
    status_code = 409

    def __init__(self):
        super().__init__(
            "A transfer with this reference number is already recorded. "
            "Check the list before adding it again.",
            "duplicate_reference",
        )


def money(value) -> str:
    return f"₹{value:,.0f}" if value == value.to_integral() else f"₹{value:,.2f}"


def check_reference(household, method, reference_id, exclude=None) -> None:
    if not reference_id:
        return
    qs = Transfer.objects.filter(
        household=household, method=method, reference_id=reference_id
    ).exclude(status=S.CANCELLED)
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    if qs.exists():
        raise DuplicateReference()


def _audit(action, request, transfer, **extra):
    audit.record(
        action,
        request=request,
        entity=transfer,
        changes={
            "from": transfer.sender.name,
            "to": transfer.receiver.name,
            "amount": str(transfer.amount),
            **extra,
        },
    )


def _post_sent(request, transfer: Transfer) -> None:
    txn = ledger.create(
        request=request,
        flow_class=FlowClass.SUPPORT_OUT,
        data={
            "txn_date": transfer.transfer_date,
            "amount": transfer.amount,
            "paid_by_person": transfer.sender.family_person,
            "description": f"Sent to {transfer.receiver.name}",
            "reference_no": transfer.reference_id,
            "source_type": Transaction.SourceType.SUPPORT_TRANSFER,
            "source_id": transfer.id,
        },
    )
    transfer.sent_txn = txn


def _notify_pending(request, transfer: Transfer) -> None:
    notify_members_with(
        household=request.household,
        permission="support.confirm",
        type="support.pending",
        title=f"{money(transfer.amount)} from {transfer.sender.name} is on its way",
        body="Confirm it when the money reaches the account.",
        link=f"/support?transfer={transfer.id}",
        dedupe_key=f"support-pending:{transfer.id}",
    )


def pending_alerts_resolved(household, keys: list[str]) -> list[str]:
    ids = {k.split(":", 1)[1]: k for k in keys if k.startswith("support-pending:")}
    still = {
        str(pk)
        for pk in Transfer.objects.filter(
            household=household,
            pk__in=list(ids),
            direction=D.INBOUND,
            status__in=[S.SENT, S.PARTIALLY_RECEIVED],
        ).values_list("pk", flat=True)
    }
    return [key for tid, key in ids.items() if tid not in still]


def create_transfer(*, request, data: dict) -> Transfer:
    """Record a transfer. `received_on` (inbound) confirms the full amount at once."""
    received_on: date | None = data.pop("received_on", None)
    check_reference(request.household, data["method"], data.get("reference_id", ""))
    direction = data["direction"]
    if direction == D.INTERNAL:
        data["status"] = S.RECEIVED
        data["amount_received"] = data["amount"]
    elif direction == D.INBOUND:
        data["status"] = S.SENT  # their side sent it; we confirm on arrival
    else:
        data.setdefault("status", S.SENT)
    transfer = Transfer(household=request.household, created_by=request.user, **data)
    if direction == D.OUTBOUND and transfer.status == S.SENT:
        transfer.save()
        _post_sent(request, transfer)
    transfer.save()
    _audit("transfer.created", request, transfer, direction=direction, status=transfer.status)
    if direction == D.INBOUND:
        if received_on:
            add_receipt(
                request=request,
                transfer=transfer,
                data={"received_date": received_on, "amount": transfer.amount},
            )
        else:
            _notify_pending(request, transfer)
    return transfer


def _recalculate(transfer: Transfer) -> None:
    got = transfer.receipts.filter(is_void=False).aggregate(t=Sum("amount", default=ZERO))["t"]
    transfer.amount_received = got
    if got >= transfer.amount:
        transfer.status = S.RECEIVED
    elif got > 0:
        transfer.status = S.PARTIALLY_RECEIVED
    else:
        transfer.status = S.SENT
    transfer.version += 1
    transfer.save(update_fields=["amount_received", "status", "version", "updated_at"])


def add_receipt(*, request, transfer: Transfer, data: dict) -> Receipt:
    """Confirm money arrived, in full or in part (TC-FS-02, 03, 04)."""
    transfer = (
        Transfer.objects.select_for_update()
        .select_related("sender", "receiver")
        .get(pk=transfer.pk)
    )
    if transfer.direction == D.INTERNAL:
        raise BusinessRuleError("Transfers within the family here need no receipt.", "internal")
    if transfer.status in (S.CANCELLED, S.RECEIVED):
        raise BusinessRuleError(
            f"This transfer is already {transfer.get_status_display().lower()}.", "transfer_closed"
        )
    if transfer.status == S.PENDING:
        raise BusinessRuleError("Mark the transfer as sent first.", "not_sent")
    if data["received_date"] < transfer.transfer_date:
        raise BusinessRuleError("Money cannot arrive before it was sent.", "received_before_sent")
    left = transfer.amount - transfer.amount_received
    if data["amount"] > left:
        raise BusinessRuleError(
            f"That is more than the {money(left)} still expected.", "receipt_too_large"
        )
    receipt = Receipt.objects.create(
        household=request.household, created_by=request.user, transfer=transfer, **data
    )
    if transfer.direction == D.INBOUND:
        receipt.transaction = ledger.create(
            request=request,
            flow_class=FlowClass.SUPPORT_IN,
            data={
                "txn_date": receipt.received_date,
                "amount": receipt.amount,
                "paid_by_person": (data.get("received_by") or transfer.receiver).family_person,
                "description": f"Received from {transfer.sender.name}",
                "reference_no": transfer.reference_id,
                "source_type": Transaction.SourceType.SUPPORT_RECEIPT,
                "source_id": receipt.id,
            },
        )
        receipt.save(update_fields=["transaction"])
    _recalculate(transfer)
    _audit(
        "transfer.received", request, transfer, received=str(receipt.amount), status=transfer.status
    )
    return receipt


def void_receipt(*, request, transfer: Transfer, receipt: Receipt) -> None:
    """Undo a wrong confirmation: its ledger row is voided too (TC-FS-05)."""
    transfer = (
        Transfer.objects.select_for_update()
        .select_related("sender", "receiver")
        .get(pk=transfer.pk)
    )
    if receipt.is_void:
        raise BusinessRuleError("This receipt is already voided.", "voided")
    if receipt.transaction_id:
        ledger.void(request=request, txn=receipt.transaction, reason="Receipt voided", linked=True)
    receipt.is_void = True
    receipt.voided_at = timezone.now()
    receipt.save(update_fields=["is_void", "voided_at", "updated_at"])
    _recalculate(transfer)
    _audit("transfer.receipt_voided", request, transfer, receipt=str(receipt.amount))


def mark_sent(*, request, transfer: Transfer, sent_on: date | None) -> Transfer:
    if transfer.direction != D.OUTBOUND or transfer.status != S.PENDING:
        raise BusinessRuleError("Only planned money we send can be marked as sent.", "not_pending")
    if sent_on:
        transfer.transfer_date = sent_on
    transfer.status = S.SENT
    _post_sent(request, transfer)
    transfer.version += 1
    transfer.save()
    _audit("transfer.sent", request, transfer, date=str(transfer.transfer_date))
    return transfer


def cancel(*, request, transfer: Transfer, reason: str) -> Transfer:
    if transfer.status == S.CANCELLED:
        raise BusinessRuleError("This transfer is already cancelled.", "transfer_closed")
    if transfer.receipts.filter(is_void=False, transaction__isnull=False).exists():
        raise BusinessRuleError(
            "Money was already received on this transfer. Void those receipts first.",
            "has_receipts",
        )
    if transfer.sent_txn_id:
        ledger.void(
            request=request, txn=transfer.sent_txn, reason="Transfer cancelled", linked=True
        )
    transfer.receipts.filter(is_void=False).update(is_void=True, voided_at=timezone.now())
    transfer.status = S.CANCELLED
    transfer.amount_received = ZERO
    transfer.version += 1
    transfer.save()
    _audit("transfer.cancelled", request, transfer, reason=reason)
    return transfer


LOCKED_AFTER_MONEY = {"amount", "transfer_date", "sender", "receiver", "direction", "method"}


def update(*, request, transfer: Transfer, data: dict) -> Transfer:
    """Edit details. Money already in the ledger is changed by cancelling instead."""
    changes = audit.diff(transfer, data)
    if not changes:
        return transfer
    money_moved = transfer.sent_txn_id or transfer.receipts.filter(is_void=False).exists()
    locked = LOCKED_AFTER_MONEY & set(changes)
    if locked and (money_moved or transfer.status == S.CANCELLED):
        raise BusinessRuleError(
            "Money already moved on this transfer, so amount, date and people are locked. "
            "Cancel it and record it again.",
            "transfer_locked",
        )
    if {"method", "reference_id"} & set(changes):
        check_reference(
            request.household,
            data.get("method", transfer.method),
            data.get("reference_id", transfer.reference_id),
            exclude=transfer,
        )
    for key, value in data.items():
        setattr(transfer, key, value)
    if transfer.direction == D.INTERNAL:
        transfer.amount_received = transfer.amount
    transfer.version += 1
    transfer.save()
    audit.record("transfer.updated", request=request, entity=transfer, changes=changes)
    return transfer


def _add(bucket: dict, key, field, value):
    bucket.setdefault(key, {"received": ZERO, "sent": ZERO, "internal": ZERO})
    bucket[key][field] += value


def summary(household, start: date, end: date) -> dict:
    """
    Cash-flow tiles use the real dates (when money arrived or left). The month
    table and the per-person lists use the month the money was meant for.
    """
    ledger_rows = Transaction.objects.filter(
        household=household, is_void=False, txn_date__gte=start, txn_date__lte=end
    )
    received = ledger_rows.filter(flow_class=FlowClass.SUPPORT_IN).aggregate(
        t=Sum("amount", default=ZERO)
    )["t"]
    sent = ledger_rows.filter(flow_class=FlowClass.SUPPORT_OUT).aggregate(
        t=Sum("amount", default=ZERO)
    )["t"]
    live = Transfer.objects.filter(household=household).exclude(status=S.CANCELLED)
    internal = live.filter(
        direction=D.INTERNAL, transfer_date__gte=start, transfer_date__lte=end
    ).aggregate(t=Sum("amount", default=ZERO))["t"]
    waiting = live.filter(direction=D.INBOUND, status__in=[S.SENT, S.PARTIALLY_RECEIVED])
    pending = sum((t.amount - t.amount_received for t in waiting), ZERO)
    planned = live.filter(direction=D.OUTBOUND, status=S.PENDING).aggregate(
        t=Sum("amount", default=ZERO)
    )["t"]

    # By month the money was for: last 12 months ending with `end`.
    first = month_start(end, 11)
    period_first = month_start(start)
    lowest = min(first, period_first)
    months: dict = {}
    people: dict = {"senders": {}, "receivers": {}}
    receipts = (
        Receipt.objects.filter(
            household=household,
            is_void=False,
            transfer__applicable_month__gte=lowest,
            transfer__applicable_month__lte=end,
            transfer__direction=D.INBOUND,
        )
        .values("transfer__applicable_month", "transfer__sender_id")
        .annotate(t=Sum("amount"))
    )
    for row in receipts:
        if row["transfer__applicable_month"] >= first:
            _add(months, row["transfer__applicable_month"], "received", row["t"])
        if period_first <= row["transfer__applicable_month"] <= end:
            _add(people["senders"], row["transfer__sender_id"], "received", row["t"])
    out = (
        live.filter(
            direction__in=[D.OUTBOUND, D.INTERNAL],
            applicable_month__gte=lowest,
            applicable_month__lte=end,
        )
        .exclude(status=S.PENDING)
        .values("applicable_month", "direction", "receiver_id")
        .annotate(t=Sum("amount"))
    )
    for row in out:
        field = "sent" if row["direction"] == D.OUTBOUND else "internal"
        if row["applicable_month"] >= first:
            _add(months, row["applicable_month"], field, row["t"])
        if period_first <= row["applicable_month"] <= end:
            _add(people["receivers"], row["receiver_id"], field, row["t"])

    names = {
        c.id: {
            "id": str(c.id),
            "name": c.name,
            "relationship": c.get_relationship_display(),
            "city": c.city,
        }
        for c in Contributor.objects.filter(household=household)
    }
    month_rows = []
    cursor = first
    while cursor <= end:
        row = months.get(cursor, {"received": ZERO, "sent": ZERO, "internal": ZERO})
        month_rows.append({"month": cursor.isoformat(), **{k: str(v) for k, v in row.items()}})
        cursor = month_start(cursor, -1)

    def ranked(bucket, field):
        rows = [
            {**names[pid], "amount": str(vals[field])}
            for pid, vals in bucket.items()
            if vals[field] > 0 and pid in names
        ]
        return sorted(rows, key=lambda r: -Decimal(r["amount"]))

    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "received": str(received),
        "sent": str(sent),
        "net": str(received - sent),
        "internal": str(internal),
        "pending_inbound": str(pending),
        "pending_count": waiting.count(),
        "planned_outbound": str(planned),
        "months": month_rows,
        "by_sender": ranked(people["senders"], "received"),
        "by_receiver": ranked(people["receivers"], "sent"),
        "internal_by_receiver": ranked(people["receivers"], "internal"),
    }
