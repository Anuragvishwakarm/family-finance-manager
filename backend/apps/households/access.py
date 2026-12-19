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

import logging

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated

from apps.core.permissions import IsEmailVerified
from apps.core.tenancy import set_household_context
from apps.core.views import TenantContextMixin

from .models import HouseholdMember

logger = logging.getLogger("ffm.security")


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
            member = self._support_membership(request, household_id)
        if member is None:
            # Logged (not written to audit_logs): this request is rolled back.
            logger.warning(
                "household_access_denied user=%s household=%s path=%s ip=%s",
                request.user.pk,
                household_id,
                request.path,
                request.META.get("REMOTE_ADDR"),
            )
            raise HouseholdNotFound()

        set_household_context(member.household_id)
        request.household = member.household
        request.membership = member

        if (
            member.household.is_read_only
            and request.method not in SAFE_METHODS
            and not getattr(view, "allowed_when_read_only", False)
        ):
            raise HouseholdReadOnly()

        if getattr(member, "is_support", False):
            if request.method not in SAFE_METHODS:
                raise SupportReadOnly()
            _log_support_view(request, member)

        required = view.get_required_permission(request)
        if required and not member.has_perm(required):
            raise MissingPermission()
        return True

    @staticmethod
    def _support_membership(request, household_id):
        """A Super Admin (with 2FA) holding an approved, unexpired grant (design C1)."""
        from apps.platform.permissions import has_admin_session
        from apps.platform.support import SupportMembership, active_grant

        if not household_id or not has_admin_session(request):
            return None
        set_household_context(household_id)
        grant = active_grant(household_id, request.user)
        if grant is None:
            set_household_context(None)
            return None
        return SupportMembership(grant.household, request.user, grant)


class SupportReadOnly(PermissionDenied):
    default_detail = "Support access is read-only."
    default_code = "support_read_only"


def _log_support_view(request, member) -> None:
    """Every page a support person opens shows in the household's activity log."""
    from django.db.models import F

    from apps.audit import services as audit
    from apps.audit.models import AuditLog
    from apps.platform.models import SupportAccessGrant

    SupportAccessGrant.objects.filter(pk=member.grant.pk).update(views=F("views") + 1)
    audit.record(
        "support.viewed",
        request=request,
        household_id=member.household_id,
        entity_type="support_access_grant",
        entity_id=str(member.grant.pk),
        changes={"path": request.path[:200]},
        actor_type=AuditLog.ActorType.PLATFORM_ADMIN,
    )


class HouseholdScopedMixin(TenantContextMixin):
    """
    Base for every view under /households/{household_id}/.

    Set `required_permissions = {"GET": "expense.view", "POST": "expense.add"}`.
    A method that is not listed is refused, so forgetting to list a permission
    fails closed.
    """

    permission_classes = [IsAuthenticated, IsEmailVerified, HouseholdAccess]
    required_permissions: dict[str, str] = {}

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # A method with no permission entry does not exist at all (405), e.g. the
        # PUT that DRF's generic update views add although we only use PATCH.
        self.http_method_names = [
            m
            for m in self.http_method_names
            if m in ("options", "head") or m.upper() in self.required_permissions
        ]

    def get_required_permission(self, request) -> str | None:
        method = "GET" if request.method in ("HEAD", "OPTIONS") else request.method
        if method not in self.required_permissions:
            raise MissingPermission()
        return self.required_permissions[method]

    def get_queryset(self):
        # Lock 1: filter by household in Python, even though RLS also does it.
        return super().get_queryset().filter(household_id=self.request.household.id)
