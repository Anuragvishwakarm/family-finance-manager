"""Bill rules (design 10.4): status, payments posting to the ledger, monthly bills."""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError
from apps.ledger import services as ledger
from apps.ledger.calculations import month_start
from apps.ledger.models import FlowClass, Transaction
from apps.notifications.services import keys_by_id, notify_members_with, reminder_stage

from .models import Bill, BillAccount, BillPayment

GENERATE_DAYS_AHEAD = 35  # W4: next month's bill appears about 35 days before it is due


def due_date_for(account: BillAccount, month: date) -> date:
    """The due day in that month, moved to the last day when the month is shorter."""
    last = monthrange(month.year, month.month)[1]
    return month.replace(day=min(account.due_day, last))


def is_overdue(bill: Bill, today: date) -> bool:
    return bill.status in (Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID) and today > bill.due_date


def recalculate(bill: Bill) -> None:
    paid = bill.payments.filter(is_void=False).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    bill.amount_paid = paid
    if bill.status != Bill.Status.CANCELLED:
        if paid == 0:
            bill.status = Bill.Status.UNPAID
        elif paid < bill.amount:
            bill.status = Bill.Status.PARTIALLY_PAID
        else:
            bill.status = Bill.Status.PAID
    bill.version += 1
    bill.save()


def ensure_bills(household, today: date, created_by_id=None) -> int:
    """
    Create this month's (and, close to the due date, next month's) bill for
    every active account that has a usual amount. Safe to run any number of
    times: one bill per account per month is a database rule.
    """
    horizon = month_start(today + timedelta(days=GENERATE_DAYS_AHEAD))
    rows = []
    for account in BillAccount.objects.filter(
        household=household, is_active=True, usual_amount__isnull=False
    ):
        month = max(account.start_month, month_start(today))
        while month <= horizon:
            due = due_date_for(account, month)
            if due - timedelta(days=GENERATE_DAYS_AHEAD) <= today:
                rows.append(
                    Bill(
                        household=household,
                        account=account,
                        billing_month=month,
                        amount=account.usual_amount,
                        due_date=due,
                        is_estimate=True,
                        created_by_id=created_by_id,
                    )
                )
            month = month_start(month, -1)
    Bill.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


def flag_overdue(household, today: date) -> None:
    """One in-app alert per overdue bill (Phase 12 adds email and weekly repeats)."""
    for bill in Bill.objects.filter(
        household=household,
        status__in=[Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID],
        due_date__lt=today,
    ).select_related("account"):
        notify_members_with(
            household=household,
            permission="bill.view",
            type="bill.overdue",
            title=f"{bill.account.provider_name} bill is overdue",
            body=f"₹{bill.amount - bill.amount_paid:,.0f} was due on {bill.due_date:%d %b}.",
            link="/bills",
            dedupe_key=f"bill-overdue:{bill.id}",
        )


def flag_due(household, today: date) -> None:
    """'Bill due soon' N days before (household setting) and again on the day."""
    days = getattr(getattr(household, "settings", None), "reminder_days_before", 3)
    for bill in Bill.objects.filter(
        household=household,
        status__in=[Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID],
        due_date__gte=today,
        due_date__lte=today + timedelta(days=days),
    ).select_related("account"):
        stage = reminder_stage(bill.due_date, today)
        notify_members_with(
            household=household,
            permission="bill.view",
            type="bill.due",
            title=f"{bill.account.provider_name} bill is due "
            + ("today" if stage == "today" else f"on {bill.due_date:%d %b}"),
            body=f"₹{bill.amount - bill.amount_paid:,.0f} to pay.",
            link="/bills",
            dedupe_key=f"bill-due:{bill.id}:{stage}",
        )


def _open_bill_ids(household, ids) -> set[str]:
    return {
        str(pk)
        for pk in Bill.objects.filter(
            household=household,
            pk__in=list(ids),
            status__in=[Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID],
        ).values_list("pk", flat=True)
    }


def overdue_alerts_resolved(household, keys: list[str]) -> list[str]:
    """Overdue / due-soon alerts whose bill is now paid, cancelled or gone."""
    ids = keys_by_id(keys, "bill-overdue") | keys_by_id(keys, "bill-due")
    still_open = _open_bill_ids(household, ids)
    return [k for bid, ks in ids.items() if bid not in still_open for k in ks]


def pay(*, request, bill: Bill, data: dict) -> BillPayment:
    bill = Bill.objects.select_for_update().select_related("account").get(pk=bill.pk)
    if bill.status in (Bill.Status.PAID, Bill.Status.CANCELLED):
        raise BusinessRuleError(
            f"This bill is already {bill.get_status_display().lower()}.", "bill_closed"
        )
    amount = data["amount"]
    new_total = bill.amount_paid + amount
    if new_total > bill.amount:
        if not data.get("includes_late_fee"):
            raise BusinessRuleError(
                f"That is more than the ₹{bill.amount - bill.amount_paid:,.2f} still due. "
                "Tick 'includes a late fee' if the bill went up.",
                "overpayment",
            )
        audit.record(
            "bill.amount_changed",
            request=request,
            entity=bill,
            changes={"amount": [str(bill.amount), str(new_total)], "reason": "late fee"},
        )
        bill.amount = new_total
        bill.save(update_fields=["amount"])
    account = bill.account
    payment = BillPayment.objects.create(
        household=request.household,
        created_by=request.user,
        bill=bill,
        payment_date=data["payment_date"],
        amount=amount,
        payment_method=data.get("payment_method"),
        reference_no=data.get("reference_no", ""),
    )
    payment.transaction = ledger.create(
        request=request,
        flow_class=FlowClass.EXPENSE,
        data={
            "txn_date": payment.payment_date,
            "amount": amount,
            "category": account.category,
            "subcategory": account.subcategory,
            "payment_method": payment.payment_method,
            "description": f"{account.provider_name} bill, {bill.billing_month:%B %Y}",
            "reference_no": payment.reference_no,
            "nature": account.category.default_nature,
            "entry_mode": Transaction.EntryMode.SYSTEM,
            "source_type": Transaction.SourceType.BILL_PAYMENT,
            "source_id": payment.id,
        },
    )
    payment.save(update_fields=["transaction"])
    bill.is_estimate = False
    recalculate(bill)
    audit.record(
        "bill.paid",
        request=request,
        entity=bill,
        changes={"amount": str(amount), "provider": account.provider_name, "status": bill.status},
    )
    return payment


def void_payment(*, request, payment: BillPayment) -> Bill:
    if payment.is_void:
        raise BusinessRuleError("This payment is already voided.", "voided")
    bill = Bill.objects.select_for_update().get(pk=payment.bill_id)
    payment.is_void = True
    payment.voided_at = timezone.now()
    payment.save(update_fields=["is_void", "voided_at"])
    if payment.transaction_id:
        ledger.void(
            request=request, txn=payment.transaction, reason="Bill payment voided", linked=True
        )
    if bill.status == Bill.Status.CANCELLED:
        bill.status = Bill.Status.UNPAID
    recalculate(bill)
    audit.record(
        "bill.payment_voided",
        request=request,
        entity=bill,
        changes={"amount": str(payment.amount), "status": bill.status},
    )
    return bill


def cancel(*, request, bill: Bill) -> Bill:
    if bill.status != Bill.Status.UNPAID or bill.amount_paid:
        raise BusinessRuleError(
            "Only an unpaid bill with no payments can be cancelled.", "bill_not_cancellable"
        )
    bill.status = Bill.Status.CANCELLED
    bill.version += 1
    bill.save()
    audit.record(
        "bill.cancelled",
        request=request,
        entity=bill,
        changes={"provider": bill.account.provider_name},
    )
    return bill
