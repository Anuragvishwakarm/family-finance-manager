"""
The list of households, for the nightly job only.

Row-Level Security hides every household from the app's database user unless
one is chosen, so the worker cannot simply ask "which households exist?". The
database function `ffm_household_directory()` answers exactly that question
and nothing else: it returns ids and time zones of active households, never
any money. It runs with its owner's rights (SECURITY DEFINER), and a narrow
policy lets only that owner read the households table inside it.
"""

from django.db import connection


def active_households() -> list[tuple[str, str]]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT id, timezone FROM ffm_household_directory()")
        return [(str(hid), tz) for hid, tz in cursor.fetchall()]
