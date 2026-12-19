"""
Upgrade requests are household data (RLS). The Super Admin console lists the
pending ones through a SECURITY DEFINER function, which shows the household's
name and the plan asked for: never any money the family recorded.
Premium also goes on sale (it can be hidden again from the console).
"""

from django.db import migrations

from apps.core.rls import household_rls, owner_read

FUNCTION = """
CREATE FUNCTION ffm_admin_upgrade_requests(wanted varchar)
RETURNS TABLE (id uuid, household_id uuid, household_name varchar, plan_code varchar,
               plan_name varchar, billing_period varchar, amount numeric, status varchar,
               requested_by_name varchar, contact_phone varchar, note varchar,
               payment_reference varchar, admin_note varchar, period_end date,
               created_at timestamptz, decided_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT r.id, r.household_id, h.name, p.code, p.name, r.billing_period, r.amount, r.status,
         r.requested_by_name, r.contact_phone, r.note, r.payment_reference, r.admin_note,
         r.period_end, r.created_at, r.decided_at
    FROM subscription_upgrade_requests r
    JOIN households h ON h.id = r.household_id
    JOIN subscription_plans p ON p.id = r.plan_id
   WHERE wanted = 'ALL' OR r.status = wanted
   ORDER BY (r.status = 'PENDING') DESC, r.created_at DESC
   LIMIT 200
$$
"""


def put_premium_on_sale(apps, schema_editor):
    Plan = apps.get_model("subscriptions", "Plan")
    Plan.objects.filter(code="premium").update(
        is_public=True,
        description="More members and households, unlimited accounts, loans, projects and "
        "exports, SMS / WhatsApp reminders, insights and priority support.",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("subscriptions", "0004_upgrade_requests"),
        ("households", "0007_privacy_deletion"),
    ]

    operations = [
        household_rls("subscription_upgrade_requests"),
        owner_read("subscription_upgrade_requests"),
        migrations.RunSQL(
            FUNCTION,
            "DROP FUNCTION IF EXISTS ffm_admin_upgrade_requests(varchar)",
        ),
        migrations.RunPython(put_premium_on_sale, migrations.RunPython.noop),
    ]
