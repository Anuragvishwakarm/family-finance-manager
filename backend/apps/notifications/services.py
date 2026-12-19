import logging

from django.conf import settings
from django.core.cache import cache
from django.db import transaction

from apps.households.models import HouseholdMember

from .models import Notification, NotificationPreference
from .types import BY_CODE

logger = logging.getLogger("ffm.notifications")

EMAIL_ONCE_SECONDS = 60 * 60 * 24 * 60  # an email is never sent twice for one alert


def preferences(household, user_ids) -> dict:
    """{(user_id, type): (in_app, email)} for the people asked about."""
    return {
        (p.user_id, p.type): (p.in_app, p.email)
        for p in NotificationPreference.objects.filter(household=household, user_id__in=user_ids)
    }


def wants(prefs: dict, user_id, type: str) -> tuple[bool, bool]:
    default_email = BY_CODE[type].email if type in BY_CODE else False
    return prefs.get((user_id, type), (True, default_email))


def notify_members_with(
    *,
    household,
    permission: str | tuple[str, ...],
    type: str,
    title: str,
    body="",
    link="",
    dedupe_key: str,
) -> int:
    """
    Alert every active member holding `permission` (all of them, if a tuple):
    an in-app notification and, if they chose it, an email (design 2.15).
    """
    needed = (permission,) if isinstance(permission, str) else permission
    members = [
        m
        for m in HouseholdMember.objects.filter(
            household=household, status=HouseholdMember.Status.ACTIVE
        ).select_related("role", "user")
        if all(m.has_perm(p) for p in needed)
    ]
    prefs = preferences(household, [m.user_id for m in members])
    # ON CONFLICT DO NOTHING: RLS only lets each user READ their own rows, so we
    # cannot "get" someone else's notification first; the unique key de-duplicates.
    rows = []
    for m in members:
        in_app, email = wants(prefs, m.user_id, type)
        if in_app:
            rows.append(
                Notification(
                    household=household,
                    user_id=m.user_id,
                    dedupe_key=dedupe_key,
                    type=type,
                    title=title,
                    body=body,
                    link=link,
                )
            )
        if email:
            _queue_email(household, m.user, type, title, body, link, dedupe_key)
    Notification.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


def email_text(household, type: str, title: str, body: str, link: str) -> tuple[str, str]:
    """Subject and body. No amounts unless the household allows them (privacy)."""
    show_amounts = getattr(getattr(household, "settings", None), "email_amounts_enabled", False)
    kind = BY_CODE.get(type)
    if show_amounts:
        subject, text = title, f"{title}\n{body}".strip()
    else:
        subject = kind.label if kind else "Reminder"
        text = kind.email_text if kind else "You have a new reminder."
    url = f"{settings.FRONTEND_URL}/{household.id}{link}"
    footer = (
        "\n\nOpen Family Finance to see the details:\n"
        f"{url}\n\nYou can choose which emails you get under Settings, My notifications."
    )
    return f"{household.name}: {subject}", f"{text}{footer}"


def _queue_email(household, user, type, title, body, link, dedupe_key) -> None:
    # cache.add is atomic and only succeeds once, so re-running the nightly job
    # (or two workers at once) never sends the same email twice.
    if not cache.add(f"notif-email:{household.id}:{user.pk}:{dedupe_key}", 1, EMAIL_ONCE_SECONDS):
        return
    from apps.core.tasks import send_email

    subject, text = email_text(household, type, title, body, link)
    transaction.on_commit(lambda: send_email.delay(user.email, subject, text))


# Alerts that stop being true (an overdue bill that is now paid) are marked read
# when their owner next opens the list. Each feature app registers a checker:
# type -> fn(household, keys) returning the dedupe keys that no longer apply.
# This runs per user because RLS lets each person touch only their own rows.
STALE_CHECKS: dict = {}


def register_stale_check(type: str, fn) -> None:
    STALE_CHECKS[type] = fn


def settle_stale(household, user) -> int:
    from django.utils import timezone

    unread = Notification.objects.filter(
        household=household, user=user, read_at__isnull=True, type__in=list(STALE_CHECKS)
    )
    by_type: dict[str, list[str]] = {}
    for kind, key in unread.values_list("type", "dedupe_key"):
        by_type.setdefault(kind, []).append(key)
    stale: set[str] = set()
    for kind, keys in by_type.items():
        stale |= set(STALE_CHECKS[kind](household, keys))
    if not stale:
        return 0
    return unread.filter(dedupe_key__in=stale).update(read_at=timezone.now())


def keys_by_id(keys: list[str], prefix: str) -> dict[str, list[str]]:
    """'bill-due:<id>:today' -> {'<id>': [...]} for the keys starting with prefix."""
    out: dict[str, list[str]] = {}
    for key in keys:
        if key.startswith(f"{prefix}:"):
            out.setdefault(key.split(":")[1], []).append(key)
    return out


def reminder_stage(due, today) -> str | None:
    """'soon' from N days before, 'today' on the day: two reminders per item."""
    if due == today:
        return "today"
    if due > today:
        return "soon"
    return None
