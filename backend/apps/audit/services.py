"""
Write an audit entry:

    audit.record("member.removed", request=request, entity=member,
                 changes={"status": ["ACTIVE", "REMOVED"]})

The entry is saved in the same database transaction as the change itself, so
if the change is rolled back, its audit entry disappears with it.
"""

import json
import uuid

from django.db import connection
from django.utils import timezone

from .models import AuditLog


def _client_ip(request):
    return request.META.get("REMOTE_ADDR") or None if request else None


def _request_id(request):
    if request is None:
        return ""
    if not hasattr(request, "_audit_request_id"):
        header = request.META.get("HTTP_X_REQUEST_ID", "")[:64]
        request._audit_request_id = header or uuid.uuid4().hex
    return request._audit_request_id


def record(
    action: str,
    *,
    request=None,
    actor=None,
    household_id=None,
    entity=None,
    entity_type: str = "",
    entity_id: str = "",
    changes: dict | None = None,
    actor_type: str = AuditLog.ActorType.USER,
) -> None:
    if actor is None and request is not None and getattr(request, "user", None):
        actor = request.user if request.user.is_authenticated else None
    if household_id is None and request is not None:
        household = getattr(request, "household", None)
        household_id = getattr(household, "id", None)
    if entity is not None:
        entity_type = entity_type or entity._meta.label_lower.split(".")[-1]
        entity_id = entity_id or str(entity.pk)
    # A plain INSERT without "RETURNING": Row-Level Security would hide a
    # returned row that has no household (e.g. a failed login), and the app
    # role may not read those rows anyway.
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO {AuditLog._meta.db_table} (household_id, actor_user_id, actor_type, "  # nosec B608 - constant table name
            "action, entity_type, entity_id, changes, ip, user_agent, request_id, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                household_id,
                getattr(actor, "pk", None),
                actor_type,
                action,
                entity_type,
                str(entity_id),
                json.dumps(changes or {}, default=str),
                _client_ip(request),
                request.META.get("HTTP_USER_AGENT", "")[:255] if request else "",
                _request_id(request),
                timezone.now(),
            ],
        )


def diff(instance, data: dict) -> dict:
    """{field: [old, new]} for fields whose value changes."""
    changes = {}
    for field, new in data.items():
        old = getattr(instance, field, None)
        if old != new:
            changes[field] = [_plain(old), _plain(new)]
    return changes


def _plain(value):
    if value is None or isinstance(value, (bool, int, float, str, list, dict)):
        return value
    return str(value)
