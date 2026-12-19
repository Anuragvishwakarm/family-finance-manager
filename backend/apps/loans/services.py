"""
Loan rules (design 2.9, 10.5, W5, W6). Views call these; the arithmetic is in
calc.py. Functions that change the future (prepay, rate change, close) take
`commit`: with commit=False they only return the preview the user confirms.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.catalog.models import Category
from apps.households.errors import BusinessRuleError
from apps.ledger import services as ledger
from apps.ledger.calculations import month_end, month_start
from apps.ledger.models import FlowClass, Transaction
from apps.notifications.services import notify_members_with

from . import calc
from .models import Loan, LoanInstallment, LoanPayment, LoanRateChange

ZERO = calc.ZERO
OPEN = [LoanInstallment.Status.SCHEDULED, LoanInstallment.Status.PARTIALLY_PAID]


# ---- reading ---------------------------------------------------------------


def current_rows(loan: Loan):
    return loan.installments.exclude(status=LoanInstallment.Status.SUPERSEDED).order_by(
        "installment_no"
    )


def _paid_sums(loan: Loan) -> dict:
    return loan.payments.filter(is_void=False).aggregate(
        principal=Sum("principal_amount", default=ZERO),
        interest=Sum("interest_amount", default=ZERO),
        charges=Sum("charges_amount", default=ZERO),
    )


def outstanding(loan: Loan) -> Decimal:
    """Opening outstanding minus every principal repaid (TC-LOAN-06)."""
    return loan.opening_outstanding - _paid_sums(loan)["principal"]


def paid_on_row(row: LoanInstallment) -> dict:
    return row.payments.filter(is_void=False).aggregate(
        total=Sum("amount", default=ZERO),
        principal=Sum("principal_amount", default=ZERO),
        interest=Sum("interest_amount", default=ZERO),
        charges=Sum("charges_amount", default=ZERO),
    )


def snapshot(loan: Loan) -> dict:
    """Totals for the loan list, detail page and dashboard."""
    sums = _paid_sums(loan)
    rows = list(current_rows(loan))
    open_rows = [r for r in rows if r.status in OPEN]
    owed = loan.opening_outstanding - sums["principal"]
    return {
        "outstanding": owed,
        "principal_paid": sums["principal"],
        "interest_paid": sums["interest"],
        "charges_paid": sums["charges"],
        "paid_count": sum(1 for r in rows if r.status == LoanInstallment.Status.PAID),
        "remaining_count": len(open_rows) if loan.status == Loan.Status.ACTIVE else 0,
        "remaining_interest": sum((r.interest_component for r in open_rows), ZERO),
        "next_installment": open_rows[0]
        if open_rows and loan.status == Loan.Status.ACTIVE
        else None,
        "closure_date": rows[-1].due_date if rows else None,
        "percent_repaid": int((loan.opening_outstanding - owed) * 100 / loan.opening_outstanding),
    }


# ---- building schedules ----------------------------------------------------


def _build(loan: Loan, balance, *, rate, first_due, start_no, emi=None, months=None):
    """Rows for `balance`, either with a fixed EMI or over a fixed number of months."""
    try:
        if loan.interest_method == Loan.Method.FLAT:
            return calc.flat_schedule(
                balance, rate, months, first_due, loan.emi_day, start_no=start_no
            )
        if emi is None:
            emi = calc.reducing_emi(balance, rate, months)
            return calc.reducing_schedule(
                balance, rate, emi, first_due, loan.emi_day, start_no, months=months
            )
        return calc.reducing_schedule(balance, rate, emi, first_due, loan.emi_day, start_no)
    except calc.EmiTooSmall as exc:
        raise BusinessRuleError(str(exc), "emi_too_small") from None


def preview_new_loan(data: dict) -> dict:
    """POST loans/schedule-preview and loan creation share this."""
    months = data["tenure_months"]
    balance = data["opening_outstanding"]
    method = data["interest_method"]
    if method == Loan.Method.FLAT:
        suggested = calc.flat_emi(balance, data["annual_rate"], months)
    else:
        suggested = calc.reducing_emi(balance, data["annual_rate"], months)
    emi = data.get("emi_amount") or suggested
    shell = Loan(interest_method=method, emi_day=data["emi_day"])
    if method == Loan.Method.FLAT:
        rows = _build(
            shell,
            balance,
            rate=data["annual_rate"],
            first_due=data["first_emi_date"],
            start_no=1,
            months=months,
        )
    elif data.get("emi_amount"):  # the bank's EMI, if it differs from ours
        rows = _build(
            shell,
            balance,
            rate=data["annual_rate"],
            first_due=data["first_emi_date"],
            start_no=1,
            emi=emi,
        )
    else:
        rows = _build(
            shell,
            balance,
            rate=data["annual_rate"],
            first_due=data["first_emi_date"],
            start_no=1,
            months=months,
        )
    total_interest = sum((r.interest_component for r in rows), ZERO)
    return {
        "suggested_emi": suggested,
        "emi_amount": rows[0].emi_amount if method == Loan.Method.FLAT else calc.money(emi),
        "months": len(rows),
        "total_interest": total_interest,
        "total_payable": total_interest + calc.money(balance),
        "closure_date": rows[-1].due_date,
        "effective_rate": (
            calc.effective_annual_rate(balance, rows[0].emi_amount, months)
            if method == Loan.Method.FLAT
            else None
        ),
        "rows": rows,
    }


def _save_rows(loan: Loan, rows, version: int) -> None:
    LoanInstallment.objects.bulk_create(
        [
            LoanInstallment(
                household_id=loan.household_id,
                loan=loan,
                schedule_version=version,
                **vars(r),
            )
            for r in rows
        ]
    )


def _supersede(rows, version: int) -> None:
    LoanInstallment.objects.filter(pk__in=[r.pk for r in rows]).update(
        status=LoanInstallment.Status.SUPERSEDED, superseded_by=version
    )


def _replace_future(loan: Loan, old_rows, new_rows, *, emi=None) -> None:
    """Swap unpaid rows for a new schedule version (paid rows are never touched)."""
    version = loan.schedule_version + 1
    _supersede(old_rows, version)
    _save_rows(loan, new_rows, version)
    loan.schedule_version = version
    if emi is not None:
        loan.emi_amount = emi
    loan.version += 1
    loan.save(update_fields=["schedule_version", "emi_amount", "version", "updated_at"])


# ---- creating --------------------------------------------------------------


def system_category(household_id, name: str) -> Category:
    return Category.objects.get(
        household_id=household_id, kind="EXPENSE", parent__isnull=True, name=name
    )


def create_loan(*, request, data: dict) -> Loan:
    from apps.subscriptions import entitlements

    entitlements.check(request.household, "loans.max_active")
    plan = preview_new_loan(data)
    loan = Loan.objects.create(
        household=request.household,
        created_by=request.user,
        **{**data, "emi_amount": plan["emi_amount"]},
    )
    _save_rows(loan, plan["rows"], 1)
    if loan.record_disbursement and not loan.is_running:
        loan.disbursement_txn = ledger.create(
            request=request,
            flow_class=FlowClass.LOAN_RECEIVED,
            data={
                "txn_date": loan.disbursement_date or loan.opening_date,
                "amount": loan.principal_amount,
                "description": f"{loan} received",
                "entry_mode": Transaction.EntryMode.SYSTEM,
                "source_type": Transaction.SourceType.LOAN_PAYMENT,
                "source_id": loan.id,
            },
        )
        loan.save(update_fields=["disbursement_txn"])
    audit.record(
        "loan.created",
        request=request,
        entity=loan,
        changes={
            "loan": str(loan),
            "outstanding": str(loan.opening_outstanding),
            "rate": str(loan.annual_rate),
            "emi": str(loan.emi_amount),
        },
    )
    return loan


# ---- paying ----------------------------------------------------------------


def _ensure_active(loan: Loan) -> None:
    if loan.status != Loan.Status.ACTIVE:
        raise BusinessRuleError(f"This loan is {loan.get_status_display().lower()}.", "loan_closed")


def _post(request, loan: Loan, payment: LoanPayment, label: str) -> None:
    """Interest + charges as one EXPENSE, principal as one LOAN_PRINCIPAL (TC-LOAN-07)."""
    common = {
        "txn_date": payment.payment_date,
        "payment_method": payment.payment_method,
        "reference_no": payment.reference_no,
        "entry_mode": Transaction.EntryMode.SYSTEM,
        "source_type": Transaction.SourceType.LOAN_PAYMENT,
        "source_id": payment.id,
        "paid_by_person": loan.borrower_person,
    }
    cost = payment.interest_amount + payment.charges_amount
    if cost > 0:
        name = "Loan interest" if payment.interest_amount else "Bank charges"
        category = system_category(loan.household_id, name)
        payment.expense_txn = ledger.create(
            request=request,
            flow_class=FlowClass.EXPENSE,
            data={
                **common,
                "amount": cost,
                "category": category,
                "nature": category.default_nature,
                "description": f"{loan} {label}: interest"
                + (" and charges" if payment.charges_amount and payment.interest_amount else "")
                if payment.interest_amount
                else f"{loan} {label}: charges",
            },
        )
    if payment.principal_amount > 0:
        payment.principal_txn = ledger.create(
            request=request,
            flow_class=FlowClass.LOAN_PRINCIPAL,
            data={
                **common,
                "amount": payment.principal_amount,
                "description": f"{loan} {label}: principal",
            },
        )
    payment.save(update_fields=["expense_txn", "principal_txn"])


def _new_payment(request, loan, **fields) -> LoanPayment:
    return LoanPayment.objects.create(
        household=request.household,
        created_by=request.user,
        loan=loan,
        version_before=loan.schedule_version,
        emi_before=loan.emi_amount,
        **fields,
    )


def _refresh_row(row: LoanInstallment) -> None:
    paid = paid_on_row(row)["total"]
    if paid >= row.emi_amount:
        row.status = LoanInstallment.Status.PAID
    elif paid > 0:
        row.status = LoanInstallment.Status.PARTIALLY_PAID
    else:
        row.status = LoanInstallment.Status.SCHEDULED
    row.save(update_fields=["status", "updated_at"])


def _close_if_repaid(loan: Loan, on: date, status=Loan.Status.CLOSED) -> None:
    if outstanding(loan) > 0:
        return
    leftover = list(current_rows(loan).filter(status__in=OPEN))
    if leftover:
        version = loan.schedule_version + 1
        _supersede(leftover, version)
        loan.schedule_version = version
    loan.status = status
    loan.closed_on = on
    loan.version += 1
    loan.save(update_fields=["status", "closed_on", "schedule_version", "version", "updated_at"])


def default_split(row: LoanInstallment, amount=None) -> dict:
    """What is still due on an instalment: interest first, then principal."""
    paid = paid_on_row(row)
    interest_due = max(row.interest_component - paid["interest"], ZERO)
    principal_due = max(row.principal_component - paid["principal"], ZERO)
    total_due = interest_due + principal_due
    amount = total_due if amount is None else amount
    interest = min(amount, interest_due)
    return {"amount": amount, "interest": interest, "principal": amount - interest}


def pay_emi(*, request, loan: Loan, data: dict) -> LoanPayment:
    """W5: mark an EMI paid. The split comes from the schedule unless the bank says otherwise."""
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    _ensure_active(loan)
    row = data.get("installment")
    if row is None:
        row = current_rows(loan).filter(status__in=OPEN).first()
    if row is None or row.loan_id != loan.id or row.status not in OPEN:
        raise BusinessRuleError("That instalment is not due.", "installment_not_open")
    charges = data.get("charges_amount") or ZERO
    split = default_split(row, (data["amount"] - charges) if data.get("amount") else None)
    source = LoanPayment.Split.SCHEDULE
    principal, interest = split["principal"], split["interest"]
    if data.get("principal_amount") is not None or data.get("interest_amount") is not None:
        principal = data.get("principal_amount") or ZERO
        interest = data.get("interest_amount") or ZERO
        if (principal, interest) != (split["principal"], split["interest"]):
            source = LoanPayment.Split.USER_OVERRIDE
    amount = principal + interest + charges
    if data.get("amount") and data["amount"] != amount:
        raise BusinessRuleError(
            "Principal, interest and charges must add up to the amount paid.", "split_mismatch"
        )
    if amount <= 0:
        raise BusinessRuleError("Enter an amount.", "amount_required")
    owed = outstanding(loan)
    if principal > owed:
        raise BusinessRuleError(
            f"Principal ₹{principal:,.2f} is more than the ₹{owed:,.2f} still owed.",
            "principal_too_high",
        )
    payment = _new_payment(
        request,
        loan,
        installment=row,
        payment_date=data["payment_date"],
        payment_type=LoanPayment.Type.EMI,
        amount=amount,
        principal_amount=principal,
        interest_amount=interest,
        charges_amount=charges,
        payment_method=data.get("payment_method") or loan.payment_method,
        reference_no=data.get("reference_no", ""),
        split_source=source,
    )
    _post(request, loan, payment, f"EMI {row.installment_no}")
    _refresh_row(row)
    owed = outstanding(loan)
    if owed <= 0:
        _close_if_repaid(loan, payment.payment_date)
    elif row.status == LoanInstallment.Status.PAID and owed != row.closing_balance:
        # The bank split differed from ours: rebuild what is left, keeping the EMI.
        later = list(current_rows(loan).filter(status=LoanInstallment.Status.SCHEDULED))
        if later and loan.interest_method == Loan.Method.REDUCING:
            rows = _build(
                loan,
                owed,
                rate=loan.annual_rate,
                first_due=later[0].due_date,
                start_no=later[0].installment_no,
                emi=loan.emi_amount,
            )
            _replace_future(loan, later, rows)
    audit.record(
        "loan.emi_paid",
        request=request,
        entity=loan,
        changes={
            "loan": str(loan),
            "installment": row.installment_no,
            "amount": str(amount),
            "principal": str(principal),
            "interest": str(interest),
            "split": source,
        },
    )
    return payment


def _future_rows(loan: Loan):
    rows = list(current_rows(loan).filter(status=LoanInstallment.Status.SCHEDULED))
    if not rows:
        raise BusinessRuleError("There are no future instalments to change.", "no_future_rows")
    return rows


def _compare(loan, old_rows, new_rows) -> dict:
    old_interest = sum((r.interest_component for r in old_rows), ZERO)
    new_interest = sum((r.interest_component for r in new_rows), ZERO)
    return {
        "old_emi": loan.emi_amount,
        "new_emi": new_rows[0].emi_amount if new_rows else ZERO,
        "old_months": len(old_rows),
        "new_months": len(new_rows),
        "old_closure_date": old_rows[-1].due_date,
        "new_closure_date": new_rows[-1].due_date if new_rows else None,
        "interest_change": new_interest - old_interest,
    }


def prepay(*, request, loan: Loan, data: dict, commit: bool) -> dict:
    """W6: principal-only payment, then reduce the tenure or the EMI."""
    loan = Loan.objects.select_for_update().get(pk=loan.pk) if commit else loan
    _ensure_active(loan)
    if loan.interest_method == Loan.Method.FLAT:
        raise BusinessRuleError(
            "Flat-rate loans charge interest on the original amount, so a part prepayment "
            "does not lower it. Use Close loan to repay it in full.",
            "flat_prepayment",
        )
    amount = data["amount"]
    owed = outstanding(loan)
    if amount >= owed:
        raise BusinessRuleError(
            f"That repays the whole ₹{owed:,.2f}. Use Close loan instead.", "use_close"
        )
    old_rows = _future_rows(loan)
    option = data["prepayment_option"]
    first = old_rows[0]
    if option == LoanPayment.Option.REDUCE_TENURE:
        new_rows = _build(
            loan,
            owed - amount,
            rate=loan.annual_rate,
            first_due=first.due_date,
            start_no=first.installment_no,
            emi=loan.emi_amount,
        )
    else:
        new_rows = _build(
            loan,
            owed - amount,
            rate=loan.annual_rate,
            first_due=first.due_date,
            start_no=first.installment_no,
            months=len(old_rows),
        )
    result = {**_compare(loan, old_rows, new_rows), "new_outstanding": owed - amount}
    result["interest_saved"] = -result.pop("interest_change")
    if not commit:
        return result
    charges = data.get("charges_amount") or ZERO
    payment = _new_payment(
        request,
        loan,
        payment_date=data["payment_date"],
        payment_type=LoanPayment.Type.PREPAYMENT,
        amount=amount + charges,
        principal_amount=amount,
        charges_amount=charges,
        prepayment_option=option,
        payment_method=data.get("payment_method") or loan.payment_method,
        reference_no=data.get("reference_no", ""),
    )
    _post(request, loan, payment, "prepayment")
    new_emi = new_rows[0].emi_amount if option == LoanPayment.Option.REDUCE_EMI else None
    _replace_future(loan, old_rows, new_rows, emi=new_emi)
    audit.record(
        "loan.prepaid",
        request=request,
        entity=loan,
        changes={
            "loan": str(loan),
            "amount": str(amount),
            "option": option,
            "interest_saved": str(result["interest_saved"]),
        },
    )
    return {**result, "payment": payment}


def change_rate(*, request, loan: Loan, data: dict, commit: bool) -> dict:
    """Floating-rate change from an effective date; paid rows stay as they were (TC-LOAN-09)."""
    loan = Loan.objects.select_for_update().get(pk=loan.pk) if commit else loan
    _ensure_active(loan)
    if loan.interest_method == Loan.Method.FLAT:
        raise BusinessRuleError("A flat-rate loan's rate is fixed.", "flat_rate_change")
    if data["new_rate"] == loan.annual_rate:
        raise BusinessRuleError("That is already the rate.", "same_rate")
    if loan.rate_changes.filter(effective_date=data["effective_date"]).exists():
        raise BusinessRuleError("There is already a rate change on that date.", "duplicate_rate")
    open_rows = _future_rows(loan)
    old_rows = [r for r in open_rows if r.due_date >= data["effective_date"]]
    if not old_rows:
        raise BusinessRuleError("No instalments fall on or after that date.", "no_future_rows")
    first = old_rows[0]
    balance = outstanding(loan) if first.pk == open_rows[0].pk else first.opening_balance
    if data["keep"] == LoanRateChange.Keep.EMI:
        new_rows = _build(
            loan,
            balance,
            rate=data["new_rate"],
            first_due=first.due_date,
            start_no=first.installment_no,
            emi=loan.emi_amount,
        )
    else:
        new_rows = _build(
            loan,
            balance,
            rate=data["new_rate"],
            first_due=first.due_date,
            start_no=first.installment_no,
            months=len(old_rows),
        )
    result = _compare(loan, old_rows, new_rows)
    if not commit:
        return result
    LoanRateChange.objects.create(
        household=request.household,
        created_by=request.user,
        loan=loan,
        effective_date=data["effective_date"],
        old_rate=loan.annual_rate,
        new_rate=data["new_rate"],
        keep=data["keep"],
        schedule_version=loan.schedule_version + 1,
    )
    old_rate = loan.annual_rate
    loan.annual_rate = data["new_rate"]
    loan.save(update_fields=["annual_rate"])
    new_emi = new_rows[0].emi_amount if data["keep"] == LoanRateChange.Keep.TENURE else None
    _replace_future(loan, old_rows, new_rows, emi=new_emi)
    audit.record(
        "loan.rate_changed",
        request=request,
        entity=loan,
        changes={
            "loan": str(loan),
            "rate": [str(old_rate), str(data["new_rate"])],
            "keep": data["keep"],
            "from": str(data["effective_date"]),
        },
    )
    return result


def close(*, request, loan: Loan, data: dict, commit: bool) -> dict:
    """Foreclosure: pay all outstanding principal + interest to date + charges."""
    loan = Loan.objects.select_for_update().get(pk=loan.pk) if commit else loan
    _ensure_active(loan)
    owed = outstanding(loan)
    interest = data.get("interest_amount") or ZERO
    charges = data.get("charges_amount") or ZERO
    remaining = list(current_rows(loan).filter(status__in=OPEN))
    result = {
        "principal": owed,
        "interest": interest,
        "charges": charges,
        "total": owed + interest + charges,
        "interest_saved": max(
            sum((r.interest_component for r in remaining), ZERO) - interest, ZERO
        ),
    }
    if not commit:
        return result
    payment = _new_payment(
        request,
        loan,
        payment_date=data["payment_date"],
        payment_type=LoanPayment.Type.FORECLOSURE,
        amount=result["total"],
        principal_amount=owed,
        interest_amount=interest,
        charges_amount=charges,
        payment_method=data.get("payment_method") or loan.payment_method,
        reference_no=data.get("reference_no", ""),
    )
    _post(request, loan, payment, "foreclosure")
    _close_if_repaid(loan, payment.payment_date, status=Loan.Status.FORECLOSED)
    audit.record(
        "loan.closed",
        request=request,
        entity=loan,
        changes={"loan": str(loan), "amount": str(result["total"])},
    )
    return {**result, "payment": payment}


def void_payment(*, request, loan: Loan, payment: LoanPayment) -> Loan:
    """Undo the most recent payment, including any schedule change it caused."""
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    if payment.is_void:
        raise BusinessRuleError("This payment is already voided.", "voided")
    latest = loan.payments.filter(is_void=False).order_by("-created_at").first()
    if latest is None or latest.pk != payment.pk:
        raise BusinessRuleError(
            "Only the most recent payment can be undone. Undo the later ones first.",
            "not_latest_payment",
        )
    if loan.rate_changes.filter(created_at__gt=payment.created_at).exists():
        raise BusinessRuleError(
            "The rate was changed after this payment, so it can no longer be undone.",
            "rate_changed_after",
        )
    payment.is_void = True
    payment.voided_at = timezone.now()
    payment.save(update_fields=["is_void", "voided_at"])
    for txn in (payment.expense_txn, payment.principal_txn):
        if txn:
            ledger.void(request=request, txn=txn, reason="Loan payment undone", linked=True)
    if loan.schedule_version > payment.version_before:
        loan.installments.filter(schedule_version__gt=payment.version_before).delete()
        restored = loan.installments.filter(superseded_by__gt=payment.version_before)
        restored.update(status=LoanInstallment.Status.SCHEDULED, superseded_by=None)
        for row in loan.installments.filter(
            pk__in=restored.values("pk"), payments__isnull=False
        ).distinct():
            _refresh_row(row)
        loan.schedule_version = payment.version_before
        loan.emi_amount = payment.emi_before
    if payment.installment_id:
        _refresh_row(payment.installment)
    loan.status = Loan.Status.ACTIVE
    loan.closed_on = None
    loan.version += 1
    loan.save()
    audit.record(
        "loan.payment_voided",
        request=request,
        entity=loan,
        changes={"loan": str(loan), "amount": str(payment.amount), "type": payment.payment_type},
    )
    return loan


# ---- reminders and the dashboard -------------------------------------------


def flag_due_emis(household, today: date) -> None:
    """In-app 'EMI due' alert once per instalment, from N days before (settings)."""
    from datetime import timedelta

    days = getattr(getattr(household, "settings", None), "reminder_days_before", 3)
    rows = LoanInstallment.objects.filter(
        household=household,
        loan__status=Loan.Status.ACTIVE,
        status__in=OPEN,
        due_date__lte=today + timedelta(days=days),
    ).select_related("loan")
    for row in rows:
        late = row.due_date < today
        notify_members_with(
            household=household,
            permission="loan.view",
            type="loan.emi_due",
            title=f"{row.loan} EMI {'is overdue' if late else 'is due soon'}",
            body=f"EMI {row.installment_no} of ₹{row.emi_amount:,.2f} "
            f"{'was' if late else 'is'} due on {row.due_date:%d %b}.",
            link=f"/loans/{row.loan_id}",
            # One "due soon" alert from N days before, one more on the day.
            dedupe_key=f"loan-emi:{row.id}" + (":today" if row.due_date == today else ""),
        )


def emi_alerts_resolved(household, keys: list[str]) -> list[str]:
    from apps.notifications.services import keys_by_id

    ids = keys_by_id(keys, "loan-emi")
    still_open = {
        str(pk)
        for pk in LoanInstallment.objects.filter(
            household=household, pk__in=list(ids), status__in=OPEN, loan__status=Loan.Status.ACTIVE
        ).values_list("pk", flat=True)
    }
    return [k for rid, ks in ids.items() if rid not in still_open for k in ks]


def summary(household, today: date) -> dict:
    loans = list(Loan.objects.filter(household=household))
    active = [loan for loan in loans if loan.status == Loan.Status.ACTIVE]
    start, end = month_start(today), month_end(today)
    fy_month = household.fy_start_month
    fy_start = date(today.year if today.month >= fy_month else today.year - 1, fy_month, 1)
    due_rows = LoanInstallment.objects.filter(
        household=household, loan__status=Loan.Status.ACTIVE
    ).exclude(status=LoanInstallment.Status.SUPERSEDED)
    month_rows = due_rows.filter(due_date__gte=start, due_date__lte=end)
    payments = LoanPayment.objects.filter(household=household, is_void=False)
    fy = payments.filter(payment_date__gte=fy_start, payment_date__lte=today).aggregate(
        principal=Sum("principal_amount", default=ZERO),
        interest=Sum("interest_amount", default=ZERO),
    )
    nxt = due_rows.filter(status__in=OPEN).select_related("loan").order_by("due_date").first()
    owed = ZERO
    for loan in active:
        owed += outstanding(loan)
    return {
        "active_count": len(active),
        "closed_count": len(loans) - len(active),
        "outstanding": owed,
        "emi_this_month": month_rows.aggregate(t=Sum("emi_amount", default=ZERO))["t"],
        "paid_this_month": payments.filter(
            payment_date__gte=start, payment_date__lte=end, payment_type=LoanPayment.Type.EMI
        ).aggregate(t=Sum("amount", default=ZERO))["t"],
        "due_this_month_count": month_rows.filter(status__in=OPEN).count(),
        "overdue_count": due_rows.filter(status__in=OPEN, due_date__lt=today).count(),
        "principal_paid_fy": fy["principal"],
        "interest_paid_fy": fy["interest"],
        "fy_start": fy_start,
        "next_due": (
            {
                "loan_id": nxt.loan_id,
                "loan": str(nxt.loan),
                "installment_id": nxt.id,
                "installment_no": nxt.installment_no,
                "due_date": nxt.due_date,
                "amount": nxt.emi_amount - paid_on_row(nxt)["total"],
            }
            if nxt
            else None
        ),
    }
