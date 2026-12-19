"""
Helpers for writing Row-Level Security (RLS) policies in migrations.

RLS is "lock 2" of tenant isolation (design decision D5). Even if a developer
forgets `.filter(household=...)` in Python ("lock 1"), PostgreSQL itself will
refuse to return or write rows of another household.
"""

from django.db import migrations

# The current household / user, as set by apps.core.tenancy. NULLIF turns an
# empty setting into NULL, and "x = NULL" is never true, so nothing matches.
CURRENT_HOUSEHOLD = "NULLIF(current_setting('app.household_id', true), '')::uuid"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def enable_rls(table: str, using: str, with_check: str | None = None) -> migrations.RunSQL:
    """
    Turn on RLS for `table` with one policy named tenant_isolation.

    * USING decides which existing rows are visible (SELECT/UPDATE/DELETE).
    * WITH CHECK decides which new or changed rows may be written.
    * FORCE makes the policy apply even to the table owner.
    """
    with_check = with_check or using
    return migrations.RunSQL(
        sql=[
            f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY',
            f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY',
            f'CREATE POLICY tenant_isolation ON "{table}" '
            f"USING ({using}) WITH CHECK ({with_check})",
        ],
        reverse_sql=[
            f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"',
            f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY',
            f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY',
        ],
    )


def household_rls(table: str) -> migrations.RunSQL:
    """The standard policy: a row is visible only inside its own household."""
    return enable_rls(table, f"household_id = {CURRENT_HOUSEHOLD}")


def owner_read(table: str) -> migrations.RunSQL:
    """
    Let the table OWNER (never the app's user) read every row. Only the
    SECURITY DEFINER functions of the Super Admin console and the nightly job
    run as the owner, and they return counts and metadata, never money.
    """
    owner = (
        "current_user = (SELECT pg_get_userbyid(c.relowner) FROM pg_class c "
        f"WHERE c.oid = '{table}'::regclass)"  # nosec B608 - migration-time constant
    )
    return migrations.RunSQL(
        sql=f'CREATE POLICY owner_read ON "{table}" FOR SELECT USING ({owner})',
        reverse_sql=f'DROP POLICY IF EXISTS owner_read ON "{table}"',
    )
