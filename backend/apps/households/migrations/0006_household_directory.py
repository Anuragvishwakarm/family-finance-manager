"""
A tiny, read-only door through RLS for the nightly job (see directory.py).

The policy `directory_owner` lets the table OWNER read household rows. The app
connects as a different user (ffm_app), so for the app nothing changes. The
SECURITY DEFINER function runs as the owner and returns only id + time zone.
"""

from django.db import migrations, models

OWNER = (
    "current_user = (SELECT pg_get_userbyid(c.relowner) FROM pg_class c "
    "WHERE c.oid = 'households'::regclass)"
)


class Migration(migrations.Migration):
    dependencies = [("households", "0005_people_id_household")]

    operations = [
        migrations.RunSQL(
            sql=[
                f"CREATE POLICY directory_owner ON households FOR SELECT USING ({OWNER})",
                """
                CREATE FUNCTION ffm_household_directory()
                RETURNS TABLE (id uuid, timezone varchar)
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
                AS $$ SELECT h.id, h.timezone FROM households h
                      WHERE h.status = 'ACTIVE' ORDER BY h.id $$
                """,
            ],
            reverse_sql=[
                "DROP FUNCTION IF EXISTS ffm_household_directory()",
                "DROP POLICY IF EXISTS directory_owner ON households",
            ],
        ),
        migrations.AlterField(
            model_name="householdsettings",
            name="email_amounts_enabled",
            field=models.BooleanField(default=False),
        ),
    ]
