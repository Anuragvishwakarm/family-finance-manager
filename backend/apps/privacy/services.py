"""
Privacy rights under India's Digital Personal Data Protection Act, 2023 (design 11.8, M11).

  * Download everything: one ZIP with a JSON file and one CSV per table.
  * Delete a household: read-only straight away, erased after 30 days unless an
    Admin cancels.
  * Delete my account: logged out everywhere, erased after 30 days unless the
    person logs in again (that cancels it).
  * Audit records are kept (security and legal reasons, design M11); they hold
    ids and actions, not a copy of the money.
"""

import csv
import io
import json
import logging
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.db import IntegrityError, connection, models, transaction
from django.db.models.deletion import ProtectedError, RestrictedError
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.sessions import revoke_all_sessions
from apps.audit import services as audit
from apps.core.tenancy import household_context, set_user_context
from apps.households.errors import BusinessRuleError
from apps.households.models import Household, HouseholdMember
from apps.reports.exporters import safe_text

logger = logging.getLogger("ffm.privacy")

SKIP_FIELDS = {"token_hash", "secret", "password", "file", "content"}


def grace() -> timedelta:
    return timedelta(days=settings.DELETION_GRACE_DAYS)


def deletion_date(requested_at: datetime | None) -> datetime | None:
    return requested_at + grace() if requested_at else None


# ---- Export ----------------------------------------------------------------------


def household_models() -> list[type[models.Model]]:
    """Every model whose rows belong to a household (it has a `household` foreign key)."""
    found = []
    for model in apps.get_models():
        if model is Household or not model._meta.managed:
            continue
        field = next((f for f in model._meta.concrete_fields if f.name == "household"), None)
        if field is not None and getattr(field, "related_model", None) is Household:
            found.append(model)
    return sorted(found, key=lambda m: m._meta.db_table)


def _plain(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, memoryview)):
        return f"<{len(value)} bytes>"
    if value is None or isinstance(value, (bool, int, float, str, list, dict)):
        return value
    return str(value)


def _rows(model, household_id) -> list[dict]:
    fields = [
        f
        for f in model._meta.concrete_fields
        if f.name not in SKIP_FIELDS and not isinstance(f, models.BinaryField)
    ]
    names = [f.attname for f in fields]
    qs = model._base_manager.filter(household_id=household_id).values(*names)
    return [{k: _plain(v) for k, v in row.items()} for row in qs]


def export_household(household: Household, request) -> bytes:
    """Everything in the household, for the Admin to keep (JSON + one CSV per table)."""
    from apps.audit.models import AuditLog

    tables: dict[str, list[dict]] = {}
    hh = {f.attname: _plain(getattr(household, f.attname)) for f in Household._meta.concrete_fields}
    tables["households"] = [hh]
    for model in household_models():
        tables[model._meta.db_table] = _rows(model, household.id)
    tables["audit_logs"] = [
        {k: _plain(v) for k, v in row.items()}
        for row in AuditLog.objects.filter(household_id=household.id)
        .order_by("id")
        .values(
            "id",
            "created_at",
            "action",
            "actor_user_id",
            "actor_type",
            "entity_type",
            "entity_id",
            "changes",
        )
    ]
    # Who the member ids point at: names and emails of people in this household only.
    member_users = HouseholdMember.objects.filter(household=household).values_list(
        "user_id", flat=True
    )
    tables["people_with_logins"] = [
        {"id": str(u.pk), "full_name": u.full_name, "email": u.email}
        for u in User.objects.filter(pk__in=list(member_users))
    ]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        meta = {
            "household": household.name,
            "exported_at": timezone.now().isoformat(),
            "format": "Family Finance Manager full export v1",
            "note": "Amounts are in rupees as exact decimals. Ids link rows between tables.",
        }
        z.writestr("README.txt", _readme(meta, tables))
        z.writestr(
            "household.json",
            json.dumps({"meta": meta, "tables": tables}, indent=2, ensure_ascii=False),
        )
        for name, rows in tables.items():
            if rows:
                z.writestr(f"csv/{name}.csv", _csv(rows))
    audit.record(
        "household.data_exported",
        request=request,
        entity=household,
        changes={"tables": len(tables), "rows": sum(len(r) for r in tables.values())},
    )
    return buf.getvalue()


def _readme(meta, tables) -> str:
    lines = [
        f"Full data export of {meta['household']}",
        f"Made on {meta['exported_at']}",
        "",
        "household.json has everything in one file. The csv folder has one",
        "spreadsheet per table (open it in Excel or Google Sheets).",
        "",
        "Tables:",
    ]
    lines += [f"  {name}: {len(rows)} rows" for name, rows in tables.items()]
    return "\n".join(lines) + "\n"


def _csv(rows: list[dict]) -> str:
    out = io.StringIO()
    keys = list(rows[0].keys())
    w = csv.writer(out)
    w.writerow(keys)
    for row in rows:
        cells = []
        for k in keys:
            v = row.get(k)
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            cells.append(safe_text(v) if isinstance(v, str) else ("" if v is None else v))
        w.writerow(cells)
    return "\ufeff" + out.getvalue()  # BOM so Excel shows ₹ and Hindi names correctly


def export_me(user: User) -> dict:
    """A person's own account data (not their households' data: that is the Admin's)."""
    set_user_context(user.pk)
    memberships = HouseholdMember.objects.filter(user=user).select_related("role")
    return {
        "account": {
            "id": str(user.pk),
            "email": user.email,
            "full_name": user.full_name,
            "phone": user.phone,
            "date_joined": user.date_joined.isoformat(),
            "email_verified": user.is_email_verified,
            "privacy_notice_version": user.privacy_version,
            "privacy_accepted_at": _plain(user.privacy_accepted_at),
            "last_login": _plain(user.last_login),
        },
        "households": [
            {
                "household_id": str(m.household_id),
                "role": m.role.name,
                "status": m.status,
                "joined_at": _plain(m.joined_at),
            }
            for m in memberships
        ],
    }


# ---- Household deletion -----------------------------------------------------------


def _notify_household(household: Household, title: str, body: str, key: str) -> None:
    from apps.core.tasks import send_email
    from apps.notifications.services import notify_members_with

    notify_members_with(
        household=household,
        permission="household.view",
        type="household.deletion",
        title=title,
        body=body,
        link="/settings",
        dedupe_key=key,
    )
    # Always emailed (like security emails): people must not miss this.
    emails = list(
        HouseholdMember.objects.filter(
            household=household, status=HouseholdMember.Status.ACTIVE
        ).values_list("user__email", flat=True)
    )
    text = f"{body}\n\nFamily Finance Manager\n{settings.FRONTEND_URL}/{household.id}/settings\n"
    for email in emails:
        transaction.on_commit(lambda e=email: send_email.delay(e, title, text))


def request_household_deletion(household: Household, request, *, source="admin") -> Household:
    if household.status == Household.Status.DELETION_PENDING:
        raise BusinessRuleError("This household is already being deleted.", "deletion_pending")
    now = timezone.now()
    Household.objects.filter(pk=household.pk).update(
        status=Household.Status.DELETION_PENDING,
        status_before_deletion=household.status,
        deletion_requested_at=now,
        deletion_requested_by=getattr(request.user, "pk", None),
        deletion_source=source,
    )
    household.refresh_from_db()
    when = deletion_date(now).astimezone(timezone.get_default_timezone()).strftime("%d %b %Y")
    audit.record(
        "household.deletion_requested",
        request=request,
        entity=household,
        changes={"source": source, "erase_on": when},
    )
    _notify_household(
        household,
        f"{household.name} will be deleted on {when}",
        f"{request.user.full_name} asked to delete the household {household.name}. Until "
        f"{when} it is read-only and an Admin can cancel in Settings. After that, everything in "
        "it is erased for good. Download a copy from Settings if you want to keep it.",
        f"deletion:{now.date().isoformat()}",
    )
    return household


def cancel_household_deletion(household: Household, request) -> Household:
    if household.status != Household.Status.DELETION_PENDING:
        raise BusinessRuleError("This household is not being deleted.", "not_pending")
    Household.objects.filter(pk=household.pk).update(
        status=household.status_before_deletion or Household.Status.ACTIVE,
        status_before_deletion="",
        deletion_requested_at=None,
        deletion_requested_by=None,
        deletion_source="",
    )
    household.refresh_from_db()
    audit.record("household.deletion_cancelled", request=request, entity=household)
    _notify_household(
        household,
        f"{household.name} will not be deleted",
        f"{request.user.full_name} cancelled the deletion of {household.name}. "
        "Everything works as before.",
        f"deletion-cancelled:{timezone.now().isoformat()}",
    )
    return household


# ---- Account deletion ----------------------------------------------------------------


def request_account_deletion(user: User, password: str, request) -> datetime:
    from apps.core.tasks import send_email
    from apps.households.services import active_admin_count

    if not user.check_password(password):
        from rest_framework.exceptions import ValidationError

        raise ValidationError({"password": ["Your password is not right."]})
    if user.is_platform_admin:
        raise BusinessRuleError(
            "Staff accounts are removed by another Super Admin, not from here.", "staff_account"
        )

    set_user_context(user.pk)  # RLS: a person may read their own memberships
    mine = list(
        HouseholdMember.objects.filter(
            user=user, status=HouseholdMember.Status.ACTIVE
        ).select_related("role", "household")
    )
    only_member, blocked = [], []
    for m in mine:
        with household_context(m.household_id, user_id=user.pk):
            others = (
                HouseholdMember.objects.filter(
                    household_id=m.household_id, status=HouseholdMember.Status.ACTIVE
                )
                .exclude(user=user)
                .count()
            )
            if others == 0:
                only_member.append(m.household)
            elif m.role.code == "admin" and active_admin_count(m.household_id) == 1:
                blocked.append(m.household.name)
    if blocked:
        raise BusinessRuleError(
            "You are the only Admin of "
            + ", ".join(blocked)
            + ". Make someone else Admin there first (Members page), then try again.",
            "last_admin",
        )

    now = timezone.now()
    for household in only_member:
        with household_context(household.id, user_id=user.pk):
            request.household = household
            if household.status != Household.Status.DELETION_PENDING:
                request_household_deletion(household, request, source="account")
    request.household = None
    User.objects.filter(pk=user.pk).update(
        status=User.Status.DELETION_PENDING, deletion_requested_at=now
    )
    revoke_all_sessions(user)
    audit.record("user.deletion_requested", request=request, actor=user, entity=user)
    when = deletion_date(now).strftime("%d %b %Y")
    text = (
        f"Hello {user.full_name},\n\nYou asked to delete your Family Finance Manager account. "
        f"It will be erased on {when}. Changed your mind? Just log in before then and the "
        "deletion is cancelled.\n\nIf this was not you, log in now and change your password.\n"
    )
    transaction.on_commit(
        lambda: send_email.delay(user.email, "Your account will be deleted", text)
    )
    return deletion_date(now)


def cancel_account_deletion(user: User, request) -> None:
    """Called when someone whose account is waiting to be deleted logs in again."""
    User.objects.filter(pk=user.pk).update(status=User.Status.ACTIVE, deletion_requested_at=None)
    user.status = User.Status.ACTIVE
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM ffm_households_pending_deletion(%s)", [timezone.now() + grace()]
        )
        pending = [r[0] for r in cursor.fetchall()]
    for hid in pending:
        with household_context(hid, user_id=user.pk):
            household = Household.objects.filter(
                pk=hid, deletion_source="account", deletion_requested_by=user.pk
            ).first()
            if household:
                request.household = household
                request.user = user
                cancel_household_deletion(household, request)
    request.household = None
    audit.record("user.deletion_cancelled", request=request, actor=user, entity=user)


# ---- The nightly purge -----------------------------------------------------------------


def _add(total: dict, per_model: dict) -> None:
    for label, n in per_model.items():
        total[label] = total.get(label, 0) + n


def purge_household(household_id) -> dict:
    """Erase every row of one household (audit records stay). Returns rows removed per table."""
    from apps.notifications.models import Notification

    removed: dict[str, int] = {}
    with household_context(household_id):
        # Notifications are private to each person (RLS by user too), so remove
        # them one person at a time.
        people = set(
            HouseholdMember.objects.filter(household_id=household_id).values_list(
                "user_id", flat=True
            )
        )
        for uid in people:
            with household_context(household_id, user_id=uid):
                _, per_model = Notification.objects.filter(household_id=household_id).delete()
                _add(removed, per_model)
        targets = household_models()
        for _ in range(len(targets) + 1):
            stuck = False
            for model in targets:
                qs = model._base_manager.filter(household_id=household_id)
                if not qs.exists():
                    continue
                try:
                    with transaction.atomic():
                        _, per_model = qs.delete()
                    _add(removed, per_model)
                except (ProtectedError, RestrictedError, IntegrityError):
                    # Something still points at some rows (e.g. a sub-category at its
                    # parent). Delete row by row what can go now; the rest next round.
                    for obj in list(qs):
                        try:
                            with transaction.atomic():
                                _, per_model = obj.delete()
                            _add(removed, per_model)
                        except (ProtectedError, RestrictedError, IntegrityError):
                            stuck = True
            if not stuck:
                break
        Household.objects.filter(pk=household_id).delete()
        audit.record(
            "household.erased",
            household_id=household_id,
            entity_type="household",
            entity_id=str(household_id),
            actor_type="SYSTEM",
            changes={"rows": sum(removed.values())},
        )
    logger.info("Erased household %s (%s rows)", household_id, sum(removed.values()))
    return removed


def purge_user(user: User) -> None:
    """Erase personal details; history keeps a 'Deleted user' in place of the name."""
    set_user_context(user.pk)
    for m in list(HouseholdMember.objects.filter(user=user, status="ACTIVE")):
        with household_context(m.household_id, user_id=user.pk):
            HouseholdMember.objects.filter(pk=m.pk).update(status=HouseholdMember.Status.REMOVED)
    revoke_all_sessions(user)
    user.email = f"deleted-{user.pk}@deleted.invalid"
    user.full_name = "Deleted user"
    user.phone = ""
    user.totp_secret = ""
    user.totp_enabled = False
    user.is_active = False
    user.status = User.Status.DELETED
    user.set_unusable_password()
    user.save()
    audit.record("user.erased", entity_type="user", entity_id=str(user.pk), actor_type="SYSTEM")


def purge_due(now: datetime | None = None) -> dict:
    """Run by the nightly job. Each item in its own transaction."""
    cutoff = (now or timezone.now()) - grace()
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT id FROM ffm_households_pending_deletion(%s)", [cutoff])
        households = [r[0] for r in cursor.fetchall()]
    done = {"households": 0, "users": 0, "failed": 0}
    for hid in households:
        try:
            with transaction.atomic():
                purge_household(hid)
            done["households"] += 1
        except Exception:  # noqa: BLE001 - logged, the rest continue
            done["failed"] += 1
            logger.exception("Could not erase household %s", hid)
    for user in User.objects.filter(
        status=User.Status.DELETION_PENDING, deletion_requested_at__lt=cutoff
    ):
        try:
            with transaction.atomic():
                purge_user(user)
            done["users"] += 1
        except Exception:  # noqa: BLE001
            done["failed"] += 1
            logger.exception("Could not erase user %s", user.pk)
    return done
