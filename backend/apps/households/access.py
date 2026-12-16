"""
The "tenant gate": every request to /api/v1/households/{household_id}/...
passes through HouseholdAccess before any view code runs (design part 3):

  1. logged in with a valid token          (IsAuthenticated)
  2. email verified                        (IsEmailVerified)
  3. user is an ACTIVE member of household -> otherwise 404, so outsiders
                                              cannot even tell it exists
  4. household not suspended for writes    -> otherwise 403
  5. member has the permission switch      -> otherwise 403

When the member check passes we run `SET LOCAL app.household_id`, which turns
on PostgreSQL Row-Level Security for this household (lock 2). Views also filter
by household in Python (lock 1, see HouseholdScopedMixin.get_queryset).
"""

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated

from apps.core.permissions import IsEmailVerified
from apps.core.tenancy import set_household_context
from apps.core.views import TenantContextMixin

from .models import HouseholdMember


class HouseholdNotFound(NotFound):
    default_detail = "Household not found."
    default_code = "household_not_found"


class HouseholdReadOnly(PermissionDenied):
    default_detail = "This household is suspended and is read-only."
    default_code = "household_suspended"


class MissingPermission(PermissionDenied):
    default_detail = "You do not have permission to do this in this household."
    default_code = "permission_denied"


class HouseholdAccess(BasePermission):
    def has_permission(self, request, view):
        household_id = view.kwargs.get("household_id")
        # app.user_id is already set, so RLS lets us see our OWN memberships only.
        member = (
            HouseholdMember.objects.select_related("household", "role")
            .filter(
                household_id=household_id,
                user_id=request.user.pk,
                status=HouseholdMember.Status.ACTIVE,
            )
            .first()
        )
        if member is None:
            raise HouseholdNotFound()

        set_household_context(member.household_id)
        request.household = member.household
        request.membership = member

        if member.household.is_read_only and request.method not in SAFE_METHODS:
            raise HouseholdReadOnly()

        required = view.get_required_permission(request)
        if required and not member.has_perm(required):
            raise MissingPermission()
        return True


class HouseholdScopedMixin(TenantContextMixin):
    """
    Base for every view under /households/{household_id}/.

    Set `required_permissions = {"GET": "expense.view", "POST": "expense.add"}`.
    A method that is not listed is refused, so forgetting to list a permission
    fails closed.
    """

    permission_classes = [IsAuthenticated, IsEmailVerified, HouseholdAccess]
    required_permissions: dict[str, str] = {}

    def get_required_permission(self, request) -> str | None:
        method = "GET" if request.method in ("HEAD", "OPTIONS") else request.method
        if method not in self.required_permissions:
            raise MissingPermission()
        return self.required_permissions[method]

    def get_queryset(self):
        # Lock 1: filter by household in Python, even though RLS also does it.
        return super().get_queryset().filter(household_id=self.request.household.id)
