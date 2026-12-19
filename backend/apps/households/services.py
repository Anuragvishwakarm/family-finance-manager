"""
Business actions for households. Views and other apps call these functions
instead of touching the tables directly (design part 7.2).
"""

import hashlib
import secrets
import uuid
from datetime import timedelta
from typing import TYPE_CHECKING

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.catalog.defaults import seed_defaults
from apps.core.ids import uuid7
from apps.core.modules import hidden_permissions
from apps.core.tenancy import household_context, set_household_context

from . import errors
from .catalog import ADMIN, ALL_CODES, ROLE_TEMPLATES
from .models import (
    Household,
    HouseholdMember,
    HouseholdSettings,
    Invitation,
    MemberPermissionOverride,
    Permission,
    Role,
    RolePermission,
)

if TYPE_CHECKING:
    from apps.accounts.models import User


# --- Households ---------------------------------------------------------------


def seed_default_roles(household: Household) -> dict[str, Role]:
    """Create Household Admin, Family Member and Viewer for a new household."""
    permissions = {p.code: p for p in Permission.objects.all()}
    roles: dict[str, Role] = {}
    for code, template in ROLE_TEMPLATES.items():
        role = Role.objects.create(
            household=household, code=code, name=template["name"], is_system=True
        )
        RolePermission.objects.bulk_create(
            RolePermission(role=role, permission=permissions[c]) for c in template["permissions"]
        )
        roles[code] = role
    return roles


@transaction.atomic
def create_household(*, user: "User", name: str, request=None, **fields) -> Household:
    """
    Create a household with its settings and default roles, and make `user`
    its first Household Admin.

    We choose the new household's id first and switch the tenant context to it,
    so every row we insert passes the Row-Level Security "WITH CHECK" rule.
    """
    household_id = uuid7()
    with household_context(household_id, user_id=user.pk):
        household = Household.objects.create(id=household_id, name=name, created_by=user, **fields)
        HouseholdSettings.objects.create(household=household)
        roles = seed_default_roles(household)
        HouseholdMember.objects.create(
            household=household, user=user, role=roles[ADMIN], created_by=user
        )
        seed_defaults(household.id, user.pk)
        from apps.subscriptions import entitlements

        entitlements.start(household, entitlements.default_plan(), note="New household.")
        audit.record(
            "household.created",
            request=request,
            actor=user,
            household_id=household.id,
            entity=household,
            changes={"name": name, **{k: str(v) for k, v in fields.items()}},
        )
    return household


def add_member(*, household: Household, user: "User", role_code: str, added_by=None):
    """Add an existing user directly (used by tests and by invitation accept)."""
    with household_context(household.id, user_id=getattr(added_by, "pk", None)):
        role = Role.objects.get(household=household, code=role_code)
        return HouseholdMember.objects.create(
            household=household, user=user, role=role, created_by=added_by
        )


# --- Members -------------------------------------------------------------------


def active_admin_count(household_id) -> int:
    return HouseholdMember.objects.filter(
        household_id=household_id, status=HouseholdMember.Status.ACTIVE, role__code=ADMIN
    ).count()


def _ensure_not_last_admin(member: HouseholdMember) -> None:
    """Design M14: a household must always keep at least one active Admin."""
    if member.role.code == ADMIN and active_admin_count(member.household_id) <= 1:
        raise errors.last_admin()


def change_role(*, member: HouseholdMember, role: Role, request) -> HouseholdMember:
    if role.household_id != member.household_id:
        raise errors.BusinessRuleError("That role belongs to another household.", "invalid_role")
    if role.id == member.role_id:
        return member
    if role.code != ADMIN:
        _ensure_not_last_admin(member)
    old = member.role
    member.role = role
    member.save(update_fields=["role", "updated_at"])
    if role.code == ADMIN:  # admins always have everything: drop old overrides
        MemberPermissionOverride.objects.filter(member=member).delete()
    audit.record(
        "member.role_changed",
        request=request,
        entity=member,
        changes={"role": [old.code, role.code], "user": str(member.user_id)},
    )
    return member


def remove_member(*, member: HouseholdMember, request, action="member.removed") -> None:
    """Removed members keep their history; they simply lose access at once."""
    _ensure_not_last_admin(member)
    member.status = HouseholdMember.Status.REMOVED
    member.removed_at = timezone.now()
    member.save(update_fields=["status", "removed_at", "updated_at"])
    audit.record(
        action,
        request=request,
        entity=member,
        changes={"status": ["ACTIVE", "REMOVED"], "user": str(member.user_id)},
    )


def set_permission_overrides(*, member: HouseholdMember, overrides: dict, request) -> None:
    """
    Replace this member's personal switches. `overrides` maps a permission code
    to True (allow) or False (deny). Codes not listed follow the role.
    """
    if member.role.code == ADMIN:
        raise errors.BusinessRuleError(
            "Household Admins always have every permission.", "admin_has_all_permissions"
        )
    unknown = set(overrides) - set(ALL_CODES)
    if unknown:
        raise errors.BusinessRuleError(
            f"Unknown permission: {', '.join(sorted(unknown))}", "unknown_permission"
        )
    before = {o.permission.code: o.allowed for o in member.permission_overrides.all()}
    # Switches of a hidden module are not shown on screen, so keep them as they are.
    hidden = hidden_permissions()
    overrides = {c: v for c, v in overrides.items() if c not in hidden} | {
        c: v for c, v in before.items() if c in hidden
    }
    MemberPermissionOverride.objects.filter(member=member).delete()
    permissions = {p.code: p for p in Permission.objects.filter(code__in=overrides)}
    MemberPermissionOverride.objects.bulk_create(
        MemberPermissionOverride(member=member, permission=permissions[code], allowed=allowed)
        for code, allowed in overrides.items()
    )
    audit.record(
        "member.permissions_changed",
        request=request,
        entity=member,
        changes={"before": before, "after": overrides, "user": str(member.user_id)},
    )


# --- Invitations -----------------------------------------------------------------


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _new_token(household_id) -> tuple[str, str]:
    secret = secrets.token_urlsafe(32)
    return f"{household_id}.{secret}", _hash(secret)


def member_limit(household) -> int | None:
    """From the household's plan (design 12.2). None = unlimited."""
    from apps.subscriptions import entitlements

    return entitlements.limit(household, "members.max")


def _check_member_limit(household) -> None:
    limit = member_limit(household)
    if limit is not None and places_used(household.id) >= limit:
        raise errors.member_limit(limit)


def places_used(household_id) -> int:
    """Active members plus pending (not expired) invitations count toward the limit."""
    members = HouseholdMember.objects.filter(
        household_id=household_id, status=HouseholdMember.Status.ACTIVE
    ).count()
    pending = Invitation.objects.filter(
        household_id=household_id,
        status=Invitation.Status.PENDING,
        expires_at__gt=timezone.now(),
    ).count()
    return members + pending


def create_invitation(*, household: Household, email: str, role: Role, request) -> tuple:
    """Returns (invitation, token). The token is only ever shown in the email."""
    email = email.strip().lower()
    if HouseholdMember.objects.filter(
        household=household, user__email=email, status=HouseholdMember.Status.ACTIVE
    ).exists():
        raise errors.BusinessRuleError("This person is already a member.", "already_member")
    # An old pending invitation that has quietly expired should not block a new one.
    Invitation.objects.filter(
        household=household,
        email=email,
        status=Invitation.Status.PENDING,
        expires_at__lte=timezone.now(),
    ).update(status=Invitation.Status.EXPIRED)
    if Invitation.objects.filter(
        household=household, email=email, status=Invitation.Status.PENDING
    ).exists():
        raise errors.BusinessRuleError(
            "This email already has a pending invitation. Use Resend instead.", "already_invited"
        )
    _check_member_limit(household)

    token, token_hash = _new_token(household.id)
    invitation = Invitation.objects.create(
        household=household,
        email=email,
        role=role,
        token_hash=token_hash,
        invited_by=request.user,
        created_by=request.user,
        expires_at=timezone.now() + timedelta(days=settings.INVITATION_TTL_DAYS),
    )
    audit.record(
        "invitation.created",
        request=request,
        entity=invitation,
        changes={"email": email, "role": role.code},
    )
    return invitation, token


def resend_invitation(*, invitation: Invitation, request) -> tuple:
    """New link, new 7-day expiry; the old link stops working."""
    if invitation.status not in (Invitation.Status.PENDING, Invitation.Status.EXPIRED):
        raise errors.BusinessRuleError(
            "Only pending or expired invitations can be resent.", "invitation_not_pending"
        )
    if invitation.status == Invitation.Status.EXPIRED or invitation.expires_at <= timezone.now():
        _check_member_limit(invitation.household)
    token, token_hash = _new_token(invitation.household_id)
    invitation.token_hash = token_hash
    invitation.status = Invitation.Status.PENDING
    invitation.expires_at = timezone.now() + timedelta(days=settings.INVITATION_TTL_DAYS)
    invitation.save(update_fields=["token_hash", "status", "expires_at", "updated_at"])
    audit.record("invitation.resent", request=request, entity=invitation)
    return invitation, token


def revoke_invitation(*, invitation: Invitation, request) -> None:
    if invitation.status != Invitation.Status.PENDING:
        raise errors.BusinessRuleError(
            "Only pending invitations can be revoked.", "invitation_not_pending"
        )
    invitation.status = Invitation.Status.REVOKED
    invitation.save(update_fields=["status", "updated_at"])
    audit.record("invitation.revoked", request=request, entity=invitation)


class InvitationProblem(errors.BusinessRuleError):
    pass


def find_invitation(token: str) -> Invitation | None:
    """
    Look up an invitation from its link, from outside any household.

    The household id at the front of the token tells us which household to
    switch to; RLS then lets us see that household's invitations only.
    Must be called inside a transaction (every API request is one).
    """
    household_id, _, secret = (token or "").partition(".")
    if not secret:
        return None
    try:
        set_household_context(str(uuid.UUID(household_id)))
    except ValueError:
        return None
    return (
        Invitation.objects.select_related("household", "role", "invited_by")
        .filter(token_hash=_hash(secret))
        .first()
    )


def check_usable(invitation: Invitation) -> None:
    if invitation.status == Invitation.Status.ACCEPTED:
        raise InvitationProblem("This invitation has already been used.", "invitation_used")
    if invitation.status == Invitation.Status.REVOKED:
        raise InvitationProblem("This invitation was cancelled.", "invitation_revoked")
    if invitation.status == Invitation.Status.EXPIRED or invitation.expires_at <= timezone.now():
        raise InvitationProblem(
            "This invitation has expired. Ask for a new one.", "invitation_expired"
        )
    if invitation.household.status != Household.Status.ACTIVE:
        raise InvitationProblem("This household is not accepting members.", "household_suspended")


def accept_invitation(*, invitation: Invitation, user: "User", request) -> HouseholdMember:
    check_usable(invitation)
    if user.email.lower() != invitation.email.lower():
        raise InvitationProblem(
            f"This invitation was sent to {invitation.email}. "
            "Log in with that email address to accept it.",
            "invitation_email_mismatch",
        )
    member = HouseholdMember.objects.filter(household=invitation.household, user=user).first()
    if member and member.status == HouseholdMember.Status.ACTIVE:
        raise InvitationProblem("You are already a member of this household.", "already_member")
    if member:  # a former member coming back
        member.status = HouseholdMember.Status.ACTIVE
        member.role = invitation.role
        member.removed_at = None
        member.save(update_fields=["status", "role", "removed_at", "updated_at"])
        MemberPermissionOverride.objects.filter(member=member).delete()
    else:
        member = HouseholdMember.objects.create(
            household=invitation.household, user=user, role=invitation.role, created_by=user
        )
    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.accepted_user = user
    invitation.save(update_fields=["status", "accepted_at", "accepted_user", "updated_at"])
    audit.record(
        "invitation.accepted",
        request=request,
        actor=user,
        household_id=invitation.household_id,
        entity=invitation,
        changes={"role": invitation.role.code},
    )
    return member
