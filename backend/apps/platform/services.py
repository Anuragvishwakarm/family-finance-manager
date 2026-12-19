"""Super Admin actions (design 2.17). Every action is written to the audit log."""

from datetime import timedelta

import pyotp
import segno
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import AccessToken

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.tenancy import household_context
from apps.households.errors import BusinessRuleError
from apps.notifications.services import notify_members_with

from .models import MAX_HOURS, SupportAccessGrant
from .permissions import ADMIN_CLAIM

ADMIN_SESSION = timedelta(minutes=60)
ISSUER = "Family Finance"
PA = AuditLog.ActorType.PLATFORM_ADMIN


def _log(action, request, *, household_id=None, entity_type="", entity_id="", changes=None):
    audit.record(
        action,
        request=request,
        household_id=household_id,
        entity_type=entity_type,
        entity_id=entity_id,
        changes=changes,
        actor_type=PA,
    )


# ---- two-factor ---------------------------------------------------------------


def totp_setup(user) -> dict:
    """A new secret for the authenticator app (only until 2FA is switched on)."""
    if user.totp_enabled:
        raise BusinessRuleError("Two-factor login is already set up.", "totp_enabled")
    user.totp_secret = pyotp.random_base32()
    user.save(update_fields=["totp_secret", "updated_at"])
    uri = pyotp.TOTP(user.totp_secret).provisioning_uri(name=user.email, issuer_name=ISSUER)
    qr = segno.make(uri, error="m").svg_inline(scale=4, dark="#0f172a", light="#ffffff")
    return {"secret": user.totp_secret, "otpauth_uri": uri, "qr_svg": qr}


def totp_verify(request, code: str) -> str:
    """Check the 6-digit code; on success return an access token with the admin claim."""
    user = request.user
    key = f"admin-2fa-fail:{user.pk}"
    if (cache.get(key) or 0) >= 5:
        raise BusinessRuleError("Too many wrong codes. Try again in 15 minutes.", "locked")
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(
        code.replace(" ", ""), valid_window=1
    ):
        cache.set(key, (cache.get(key) or 0) + 1, 15 * 60)
        audit.record("admin.2fa_failed", request=request, actor_type=PA)
        raise BusinessRuleError("That code is not right. Check the time on your phone.", "bad_code")
    cache.delete(key)
    if not user.totp_enabled:
        user.totp_enabled = True
        user.save(update_fields=["totp_enabled", "updated_at"])
        _log("admin.2fa_enabled", request)
    token = AccessToken.for_user(user)
    token[ADMIN_CLAIM] = True
    token.set_exp(lifetime=ADMIN_SESSION)
    _log("admin.signed_in", request)
    return str(token)


# ---- metadata through the console functions ------------------------------------


def _rows(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        cols = [c.name for c in cursor.description]
        return [dict(zip(cols, row, strict=True)) for row in cursor.fetchall()]


def households() -> list[dict]:
    return _rows("SELECT * FROM ffm_admin_households()")


def memberships() -> list[dict]:
    return _rows("SELECT * FROM ffm_admin_memberships()")


def platform_audit(limit=50, offset=0) -> list[dict]:
    return _rows("SELECT * FROM ffm_admin_audit(%s, %s)", [limit, offset])


# ---- households ------------------------------------------------------------------


def set_household_status(request, household_id, status: str, reason: str) -> None:
    from apps.households.models import Household

    with household_context(household_id):
        household = Household.objects.filter(pk=household_id).first()
        if household is None:
            raise BusinessRuleError("Household not found.", "not_found")
        if household.status == Household.Status.DELETION_PENDING:
            raise BusinessRuleError("This household is being deleted.", "deletion_pending")
        old = household.status
        if old == status:
            raise BusinessRuleError(f"The household is already {status.lower()}.", "no_change")
        Household.objects.filter(pk=household_id).update(status=status)
        _log(
            "household.suspended" if status == "SUSPENDED" else "household.reactivated",
            request,
            household_id=household_id,
            entity_type="household",
            entity_id=str(household_id),
            changes={"status": [old, status], "reason": reason},
        )


def change_plan(request, household_id, plan, period_end, note: str) -> None:
    from apps.households.models import Household
    from apps.subscriptions import entitlements

    with household_context(household_id):
        household = Household.objects.get(pk=household_id)
        old = entitlements.current(household)
        entitlements.start(
            household, plan, period_end=period_end, changed_by=request.user, note=note
        )
        _log(
            "subscription.changed",
            request,
            household_id=household_id,
            entity_type="subscription",
            changes={"plan": [old.plan.code, plan.code], "period_end": period_end, "note": note},
        )


# ---- users -----------------------------------------------------------------------


def set_user_status(request, user, suspend: bool, reason: str) -> None:
    if user.pk == request.user.pk:
        raise BusinessRuleError("You cannot suspend yourself.", "self")
    if suspend and user.is_platform_admin:
        raise BusinessRuleError("Another Super Admin cannot be suspended here.", "platform_admin")
    user.status = user.Status.SUSPENDED if suspend else user.Status.ACTIVE
    user.is_active = not suspend
    user.save(update_fields=["status", "is_active", "updated_at"])
    if suspend:  # sign them out everywhere
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
    _log(
        "user.suspended" if suspend else "user.reactivated",
        request,
        entity_type="user",
        entity_id=str(user.pk),
        changes={"reason": reason},
    )


# ---- support access ---------------------------------------------------------------


def request_access(request, household_id, reason: str) -> SupportAccessGrant:
    from apps.households.models import Household

    with household_context(household_id):
        household = Household.objects.filter(pk=household_id).first()
        if household is None:
            raise BusinessRuleError("Household not found.", "not_found")
        now = timezone.now()
        open_ = [
            g
            for g in SupportAccessGrant.objects.filter(household_id=household_id)
            if g.live_status(now) in ("REQUESTED", "ACTIVE")
        ]
        if open_:
            raise BusinessRuleError(
                "There is already a request or an active grant for this household.", "open_grant"
            )
        grant = SupportAccessGrant.objects.create(
            household=household, requested_by=request.user, reason=reason
        )
        _log(
            "support.requested",
            request,
            household_id=household_id,
            entity_type="support_access_grant",
            entity_id=str(grant.pk),
            changes={"reason": reason},
        )
        notify_members_with(
            household=household,
            permission="support_access.grant",
            type="support.access_request",
            title="Family Finance support asks to look at your household",
            body=f"Reason: {reason[:200]}. Approve or decline in Settings.",
            link="/settings#support-access",
            dedupe_key=f"support-access:{grant.pk}",
        )
        return grant


def decide(request, grant: SupportAccessGrant, action: str, hours: int | None = None):
    """Household side: approve, decline or end early. Called inside the household."""
    now = timezone.now()
    status = grant.live_status(now)
    if action in ("approve", "reject") and status != "REQUESTED":
        raise BusinessRuleError("This request was already answered.", "already_decided")
    if action == "revoke" and status != "ACTIVE":
        raise BusinessRuleError("This access is not active.", "not_active")
    if action == "approve":
        hours = hours or 24
        if not 1 <= hours <= MAX_HOURS:
            raise BusinessRuleError(f"Choose 1 to {MAX_HOURS} hours.", "bad_hours")
        grant.status, grant.hours = SupportAccessGrant.Status.ACTIVE, hours
        grant.expires_at = now + timedelta(hours=hours)
    elif action == "reject":
        grant.status = SupportAccessGrant.Status.REJECTED
    else:
        grant.status, grant.ended_at = SupportAccessGrant.Status.REVOKED, now
    grant.decided_by = grant.decided_by or request.user
    grant.decided_at = grant.decided_at or now
    grant.save()
    audit.record(
        {"approve": "support.approved", "reject": "support.declined", "revoke": "support.revoked"}[
            action
        ],
        request=request,
        entity=grant,
        entity_type="support_access_grant",
        changes={"hours": hours} if action == "approve" else {},
    )
    return grant
