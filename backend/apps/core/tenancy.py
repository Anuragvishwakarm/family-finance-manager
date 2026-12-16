"""
Tenant context: tells PostgreSQL which household (and which user) the current
database transaction is working for.

How it works, in simple words:
  * Every household-owned table has a Row-Level Security (RLS) policy that says
    "only show rows whose household_id equals app.household_id".
  * We set app.household_id with `set_config(..., is_local => true)`, which is
    the same as `SET LOCAL`. A LOCAL setting lives only until the current
    transaction ends. Because every API request runs in its own transaction
    (ATOMIC_REQUESTS), the setting can never leak to the next request, even
    when the database connection is reused.
  * If nothing is set, the policies match no rows at all: a bug fails closed
    (shows nothing) instead of failing open (shows everybody's data).
"""

from contextlib import contextmanager
from uuid import UUID

from django.db import connection, transaction

HOUSEHOLD_SETTING = "app.household_id"
USER_SETTING = "app.user_id"


def _require_transaction():
    if not connection.in_atomic_block:
        raise RuntimeError(
            "Tenant context can only be set inside a database transaction "
            "(use transaction.atomic() or household_context())."
        )


def _set(name: str, value) -> None:
    _require_transaction()
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config(%s, %s, true)", [name, str(value) if value else ""])


def _get(name: str) -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting(%s, true)", [name])
        return cursor.fetchone()[0] or ""


def set_user_context(user_id: UUID | str | None) -> None:
    _set(USER_SETTING, user_id)


def set_household_context(household_id: UUID | str | None) -> None:
    _set(HOUSEHOLD_SETTING, household_id)


def clear_tenant_context() -> None:
    _set(HOUSEHOLD_SETTING, None)
    _set(USER_SETTING, None)


def current_household_id() -> str:
    return _get(HOUSEHOLD_SETTING)


def current_user_id() -> str:
    return _get(USER_SETTING)


@contextmanager
def household_context(household_id, user_id=None):
    """
    Run code "inside" one household, outside of a web request.

    Used by Celery jobs, management commands and tests (design risk R2):

        with household_context(household.id):
            Expense.objects.filter(...)
    """
    with transaction.atomic():
        previous = (current_household_id(), current_user_id())
        set_household_context(household_id)
        set_user_context(user_id)
        try:
            yield
        finally:
            if connection.in_atomic_block and not connection.needs_rollback:
                set_household_context(previous[0])
                set_user_context(previous[1])
