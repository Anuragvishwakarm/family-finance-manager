"""
Free -> paid, without a payment gateway yet (design 12.4 "designed, not built").

1. A household Admin picks a plan and Monthly / Yearly: an UpgradeRequest.
2. The family pays by UPI or bank transfer (details from settings).
3. The Super Admin checks the money arrived and approves: the household moves to
   that plan until today + 1 month / 1 year (or that much after the current end,
   when renewing early). Declining tells the Admin why.

When Razorpay (or similar) is connected, step 2 and 3 become a checkout and a
webhook that call the same `approve` function.
"""

from datetime import date

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core.tenancy import household_context
from apps.households.errors import BusinessRuleError

from . import entitlements
from .models import Plan, UpgradeRequest


def add_months(d: date, months: int) -> date:
    import calendar

    index = d.year * 12 + d.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def price(plan: Plan, period: str):
    return plan.price_yearly if period == UpgradeRequest.Period.YEARLY else plan.price_monthly


def how_to_pay() -> dict:
    return {
        "upi_id": settings.PAYMENT_UPI_ID,
        "payee_name": settings.PAYMENT_PAYEE_NAME,
        "bank_details": settings.PAYMENT_BANK_DETAILS,
        "contact_email": settings.PAYMENT_CONTACT_EMAIL,
    }


def request_upgrade(*, request, plan: Plan, period: str, note: str, phone: str) -> UpgradeRequest:
    household = request.household
    if not plan.is_public or plan.is_default:
        raise BusinessRuleError("This plan can't be bought.", "plan_not_for_sale")
    amount = price(plan, period)
    if amount is None:
        raise BusinessRuleError("This plan has no price for that period yet.", "no_price")
    current = entitlements.current(household)
    if current.plan_id == plan.id and current.current_period_end is None:
        raise BusinessRuleError("You are already on this plan.", "same_plan")
    try:
        with transaction.atomic():
            req = UpgradeRequest.objects.create(
                household=household,
                plan=plan,
                billing_period=period,
                amount=amount,
                requested_by_id=request.user.pk,
                requested_by_name=request.user.full_name,
                contact_phone=phone,
                note=note,
            )
    except IntegrityError:
        raise BusinessRuleError(
            "You already have a request waiting. Cancel it first to change it.", "already_pending"
        ) from None
    audit.record(
        "subscription.upgrade_requested",
        request=request,
        entity=req,
        entity_type="upgrade_request",
        changes={"plan": plan.code, "period": period, "amount": str(amount)},
    )
    _tell_staff(req, household)
    return req


def _tell_staff(req: UpgradeRequest, household) -> None:
    from apps.accounts.models import User

    emails = list(
        User.objects.filter(is_platform_admin=True, status="ACTIVE").values_list("email", flat=True)
    )
    if not emails:
        return
    send_mail(
        subject=f"Upgrade request: {household.name} wants {req.plan.name}",
        message=(
            f"{req.requested_by_name} asked to move {household.name} to {req.plan.name} "
            f"({req.get_billing_period_display().lower()}, ₹{req.amount}).\n\n"
            "When the payment has arrived, approve it in the Super Admin console, "
            f"Upgrades tab:\n{settings.FRONTEND_URL}/admin-console"
        ),
        from_email=None,
        recipient_list=emails,
        fail_silently=True,
    )


def cancel(*, request, req: UpgradeRequest) -> UpgradeRequest:
    if req.status != UpgradeRequest.Status.PENDING:
        raise BusinessRuleError("Only a waiting request can be cancelled.", "not_pending")
    req.status = UpgradeRequest.Status.CANCELLED
    req.decided_at = timezone.now()
    req.save(update_fields=["status", "decided_at", "updated_at"])
    audit.record(
        "subscription.upgrade_cancelled", request=request, entity=req, entity_type="upgrade_request"
    )
    return req


def _decide(request, request_id) -> tuple[UpgradeRequest, object]:
    from apps.households.models import Household

    req = UpgradeRequest.objects.select_related("plan").filter(pk=request_id).first()
    if req is None:
        from rest_framework.exceptions import NotFound

        raise NotFound()
    if req.status != UpgradeRequest.Status.PENDING:
        raise BusinessRuleError("This request was already handled.", "not_pending")
    return req, Household.objects.get(pk=req.household_id)


def approve(*, request, household_id, request_id, payment_reference: str, note: str):
    """Super Admin: money received, switch the plan on."""
    from apps.notifications.services import notify_members_with
    from apps.platform import services as platform

    with household_context(household_id):
        req, household = _decide(request, request_id)
        today = entitlements.today_for(household)
        current = entitlements.current(household)
        start = today
        end_now = current.current_period_end
        if current.plan_id == req.plan_id and end_now and end_now >= today:
            start = end_now  # renewing early: add to the end
        months = 12 if req.billing_period == UpgradeRequest.Period.YEARLY else 1
        end = add_months(start, months)
        req.status = UpgradeRequest.Status.APPROVED
        req.payment_reference = payment_reference
        req.admin_note = note
        req.period_end = end
        req.decided_by_id = request.user.pk
        req.decided_at = timezone.now()
        req.save()
    platform.change_plan(
        request,
        household_id,
        req.plan,
        end,
        f"Paid {req.get_billing_period_display().lower()} (ref {payment_reference or 'n/a'})",
    )
    with household_context(household_id):
        platform._log(
            "subscription.upgrade_approved",
            request,
            household_id=household_id,
            entity_type="upgrade_request",
            entity_id=str(req.id),
            changes={"plan": req.plan.code, "period_end": str(end), "reference": payment_reference},
        )
        notify_members_with(
            household=household,
            permission="subscription.manage",
            type="plan.changed",
            title=f"{req.plan.name} is on until {end:%d %b %Y}",
            body="Thank you! Your payment was received.",
            link="/settings#plan",
            dedupe_key=f"upgrade:{req.id}:approved",
        )
    return req


def decline(*, request, household_id, request_id, reason: str):
    from apps.notifications.services import notify_members_with
    from apps.platform import services as platform

    with household_context(household_id):
        req, household = _decide(request, request_id)
        req.status = UpgradeRequest.Status.DECLINED
        req.admin_note = reason
        req.decided_by_id = request.user.pk
        req.decided_at = timezone.now()
        req.save()
        notify_members_with(
            household=household,
            permission="subscription.manage",
            type="plan.changed",
            title=f"Your {req.plan.name} request was not approved",
            body=reason,
            link="/plans",
            dedupe_key=f"upgrade:{req.id}:declined",
        )
        platform._log(
            "subscription.upgrade_declined",
            request,
            household_id=household_id,
            entity_type="upgrade_request",
            entity_id=str(req.id),
            changes={"reason": reason},
        )
    return req
