"""
Console chart: how many entries all households recorded per month. Returns
counts only (never amounts), like the other ffm_admin_* functions.
"""

from django.db import migrations

MONTHLY = """
CREATE FUNCTION ffm_admin_monthly_entries(since timestamptz)
RETURNS TABLE (month date, entries bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT date_trunc('month', t.created_at AT TIME ZONE 'Asia/Kolkata')::date, count(*)
    FROM transactions t
   WHERE t.created_at >= since
   GROUP BY 1
   ORDER BY 1
$$
"""


class Migration(migrations.Migration):
    dependencies = [("platform", "0002_rls_and_console_functions")]

    operations = [
        migrations.RunSQL(
            sql=[MONTHLY],
            reverse_sql=["DROP FUNCTION IF EXISTS ffm_admin_monthly_entries(timestamptz)"],
        )
    ]
