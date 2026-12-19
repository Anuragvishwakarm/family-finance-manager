"""
The ONE place that answers "is this household allowed to do that?" (design 12.1).

    entitlements.check(household, "loans.max_active")   # raises PlanLimitReached

A limit only blocks creating something NEW above the limit. A household that
moves to a smaller plan keeps everything it has (design 12.3).
"""

from datetime import date

from django.utils import timezone

from apps.core.modules import hidden_plan_features
from apps.households.errors import BusinessRuleError

from .features import BY_CODE
from .models import Plan, PlanFeature, Subscription


class PlanLimitReached(BusinessRuleError):
    default_code = "plan_limit"


def default_plan() -> Plan:
    plan = Plan.objects.filter(is_default=True).first()
    if plan is None:  # e.g. an empty database after a test flush: rebuild Free
        from .features import FREE

        plan, _ = Plan.objects.get_or_create(
            code="free",
            defaults={"name": "Free", "is_public": True, "is_default": True, "sort_order": 1},
        )
        for code, (on, value) in FREE.items():
            PlanFeature.objects.get_or_create(
                plan=plan, code=code, defaults={"enabled": on, "limit": value}
            )
    return plan


def today_for(household) -> date:
    from zoneinfo import ZoneInfo

    return timezone.now().astimezone(ZoneInfo(household.timezone)).date()


def current(household) -> Subscription:
    """The current subscription. Moves an ended one to the default (Free) plan."""
    sub = (
        Subscription.objects.select_related("plan")
        .filter(household=household, is_current=True)
        .first()
    )
    if sub is None:
        return start(household, default_plan(), note="Every household starts on the Free plan.")
    today = today_for(household)
    if sub.current_period_end and sub.current_period_end < today and not sub.plan.is_default:
        grace = 7 if sub.status == Subscription.Status.PAST_DUE else 0
        if (today - sub.current_period_end).days > grace:
            Subscription.objects.filter(pk=sub.pk).update(
                status=Subscription.Status.EXPIRED, is_current=False
            )
            return start(household, default_plan(), note=f"{sub.plan.name} ended.")
    return sub


def start(household, plan: Plan, *, period_end=None, changed_by=None, note="") -> Subscription:
    Subscription.objects.filter(household=household, is_current=True).update(is_current=False)
    sub = Subscription.objects.create(
        household=household,
        plan=plan,
        status=Subscription.Status.ACTIVE,
        current_period_start=today_for(household),
        current_period_end=period_end,
        changed_by_id=getattr(changed_by, "pk", changed_by),
        note=note,
    )
    sub.plan = plan
    return sub


def features(plan: Plan) -> dict[str, tuple[bool, int | None]]:
    rows = {f.code: (f.enabled, f.limit) for f in PlanFeature.objects.filter(plan=plan)}
    # A code missing from the plan counts as switched off.
    return {code: rows.get(code, (False, None)) for code in BY_CODE}


def limit(household, code: str) -> int | None:
    enabled, value = features(current(household).plan).get(code, (False, None))
    return value if enabled else 0


def enabled(household, code: str) -> bool:
    return features(current(household).plan).get(code, (False, None))[0]


def usage(household) -> dict[str, int]:
    """What the household uses right now, counted live from the real tables."""
    from apps.households.services import places_used
    from apps.loans.models import Loan
    from apps.moneyaccounts.models import MoneyAccount
    from apps.projects.models import Project
    from apps.recurring.models import RecurringRule
    from apps.reports.models import ExportJob

    today = today_for(household)
    month_start = today.replace(day=1)
    return {
        "members.max": places_used(household.id),
        "exports.monthly": ExportJob.objects.filter(
            household=household, created_at__date__gte=month_start
        ).count(),
        "accounts.max": MoneyAccount.objects.filter(household=household, is_archived=False).count(),
        "loans.max_active": Loan.objects.filter(
            household=household, status=Loan.Status.ACTIVE
        ).count(),
        "projects.max_active": Project.objects.filter(
            household=household,
            status__in=[Project.Status.PLANNED, Project.Status.IN_PROGRESS, Project.Status.ON_HOLD],
        ).count(),
        "recurring.max_rules": RecurringRule.objects.filter(household=household)
        .exclude(status=RecurringRule.Status.ENDED)
        .count(),
        "storage.max_mb": 0,  # receipts arrive with attachments (later phase)
    }


MESSAGES = {
    "members.max": "Your {plan} plan allows {limit} members (including pending invitations).",
    "exports.monthly": "Your {plan} plan allows {limit} exports a month. More next month.",
    "loans.max_active": "Your {plan} plan allows {limit} active loans. Close one first.",
    "accounts.max": "Your {plan} plan allows {limit} money accounts. Archive one first.",
    "projects.max_active": "Your {plan} plan allows {limit} active home projects. "
    "Complete or cancel one first.",
    "recurring.max_rules": "Your {plan} plan allows {limit} repeating payments. Stop one first.",
    "households.max_per_user": "Your plan lets you create {limit} household(s) as Admin.",
}


def check(household, code: str, *, used: int | None = None) -> None:
    """Raise PlanLimitReached if one more would go over the plan's limit."""
    sub = current(household)
    on, value = features(sub.plan).get(code, (False, None))
    if on and value is None:
        return
    if used is None:
        used = usage(household).get(code, 0)
    if not on or used + 1 > value:
        text = MESSAGES.get(code, "Your plan does not include this.").format(
            plan=sub.plan.name, limit=value or 0
        )
        raise PlanLimitReached(text, "plan_limit")


def summary(household) -> dict:
    sub = current(household)
    feats = features(sub.plan)
    used = usage(household)
    return {
        "plan": {"code": sub.plan.code, "name": sub.plan.name},
        "status": sub.status,
        "current_period_start": sub.current_period_start,
        "current_period_end": sub.current_period_end,
        "features": [
            {
                **BY_CODE[code],
                "enabled": on,
                "limit": value,
                "used": used.get(code) if BY_CODE[code]["kind"] == "limit" else None,
            }
            for code, (on, value) in feats.items()
            if code not in hidden_plan_features()
        ],
    }


def check_new_household(user) -> None:
    """households.max_per_user: households you are Admin of (best plan among them)."""
    from apps.households.models import HouseholdMember

    # RLS lets a person read their own membership rows in every household.
    admin_of = list(
        HouseholdMember.objects.filter(
            user=user, status=HouseholdMember.Status.ACTIVE, role__code="admin"
        ).values_list("household_id", flat=True)
    )
    if not admin_of:
        return
    best = features(default_plan())["households.max_per_user"]
    limits = [best[1] if best[0] else 0]
    for hid in admin_of:
        sub = (
            Subscription.objects.select_related("plan")
            .filter(household_id=hid, is_current=True)
            .first()
        )
        if sub:
            on, value = features(sub.plan)["households.max_per_user"]
            limits.append(None if on and value is None else (value if on else 0))
    limit = None if None in limits else max(limits)
    if limit is not None and len(admin_of) >= limit:
        raise PlanLimitReached(
            f"Your plan lets you be Admin of {limit} household(s). "
            "Ask someone else to create the new one, or upgrade when Premium is available.",
            "plan_limit",
        )
