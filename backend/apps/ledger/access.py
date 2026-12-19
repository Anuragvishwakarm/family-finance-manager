"""
Who can see and change which ledger rows (design part 3, steps 4 to 6).

* Income rows need income.view; expense rows need expense.view.
* A PERSONAL expense is visible to the person who added it, and to anyone with
  "expense.view_personal_others" (Admins by default), unless the household
  setting says personal entries are visible to all members.
* Editing needs edit_any, or edit_own for rows you added yourself.
"""

from django.db.models import Q

from apps.households.models import Household

from .models import FlowClass, Transaction

VIEW_PERM = {
    FlowClass.INCOME: "income.view",
    FlowClass.EXPENSE: "expense.view",
    # Loan rows (Phase 9): principal repaid and loan money received.
    FlowClass.LOAN_PRINCIPAL: "loan.view",
    FlowClass.LOAN_RECEIVED: "loan.view",
    # Family support (Phase 10): money received from / sent to family.
    FlowClass.SUPPORT_IN: "support.view",
    FlowClass.SUPPORT_OUT: "support.view",
}
EDIT_PERMS = {
    FlowClass.INCOME: ("income.edit_own", "income.edit_any"),
    FlowClass.EXPENSE: ("expense.edit_own", "expense.edit_any"),
}


def sees_all_personal(request) -> bool:
    household = request.household
    return household.personal_visibility == Household.PersonalVisibility.ALL_MEMBERS or (
        request.membership.has_perm("expense.view_personal_others")
    )


def personal_filter(request) -> Q:
    """Rows this user may see, as far as the personal/family rule goes."""
    if sees_all_personal(request):
        return Q()
    return Q(scope=Transaction.Scope.FAMILY) | Q(created_by_id=request.user.pk)


def visible_flows(request) -> list[str]:
    return [flow for flow, perm in VIEW_PERM.items() if request.membership.has_perm(perm)]


def visible_transactions(request, flows=None):
    """Every ledger row this user may see in the current household."""
    allowed = visible_flows(request)
    if flows is not None:
        allowed = [f for f in allowed if f in flows]
    return (
        Transaction.objects.filter(household=request.household, flow_class__in=allowed)
        .filter(personal_filter(request))
        .select_related(
            "category", "subcategory", "payment_method", "account", "paid_by_person", "created_by"
        )
    )


def hidden_personal_exists(request, **filters) -> bool:
    """True when personal entries matching `filters` exist that this user cannot see."""
    if sees_all_personal(request):
        return False
    return (
        Transaction.objects.filter(
            household=request.household,
            flow_class__in=visible_flows(request),
            is_void=False,
            **filters,
        )
        .exclude(personal_filter(request))
        .exists()
    )


def can_edit(request, txn: Transaction) -> bool:
    perms = EDIT_PERMS.get(txn.flow_class)
    if not perms:
        return False
    own, any_ = perms
    member = request.membership
    return member.has_perm(any_) or (member.has_perm(own) and txn.created_by_id == request.user.pk)
