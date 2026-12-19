"""
Support access (design C1): how a Super Admin with an approved grant sees a
household. They get a stand-in "membership" that can only VIEW, never change.
"""

from types import SimpleNamespace

from django.utils import timezone

from .models import SupportAccessGrant

# Views a support person may open. Personal entries of members stay hidden
# (expense.view_personal_others is not here), and exports are not allowed.
READ_PERMS = frozenset(
    {
        "household.view",
        "member.view",
        "dashboard.view",
        "income.view",
        "expense.view",
        "bill.view",
        "loan.view",
        "budget.view",
        "project.view",
        "support.view",
        "report.view",
        "audit.view",
        "subscription.view",
    }
)


class SupportMembership:
    """Looks like a HouseholdMember to the views, but can only read."""

    is_support = True

    def __init__(self, household, user, grant: SupportAccessGrant):
        self.id = None
        self.pk = None
        self.household = household
        self.household_id = household.id
        self.user = user
        self.user_id = user.pk
        self.grant = grant
        self.role = SimpleNamespace(code="support", name="Support (read-only)")
        self.role_id = None
        self.status = "ACTIVE"

    def permission_codes(self) -> frozenset[str]:
        from apps.core.modules import hidden_permissions

        return READ_PERMS - hidden_permissions()

    def has_perm(self, code: str) -> bool:
        return code in self.permission_codes()


def active_grant(household_id, user) -> SupportAccessGrant | None:
    """Call inside the household's RLS context."""
    return (
        SupportAccessGrant.objects.filter(
            household_id=household_id,
            requested_by=user,
            status=SupportAccessGrant.Status.ACTIVE,
            expires_at__gt=timezone.now(),
        )
        .order_by("-expires_at")
        .first()
    )
