"""
Support grants are household data (RLS). The Super Admin console reads
metadata through three SECURITY DEFINER functions. They run as the table
owner (allowed by the owner_read policies) and return only counts, names and
dates: never an amount, a description or a category (design C1).
"""

from django.db import migrations

from apps.core.rls import household_rls, owner_read

HOUSEHOLDS = """
CREATE FUNCTION ffm_admin_households()
RETURNS TABLE (id uuid, name varchar, status varchar, created_at timestamptz,
               members bigint, transactions bigint, last_activity timestamptz,
               plan_code varchar, plan_name varchar)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT h.id, h.name, h.status, h.created_at,
         (SELECT count(*) FROM household_members m
           WHERE m.household_id = h.id AND m.status = 'ACTIVE'),
         (SELECT count(*) FROM transactions t WHERE t.household_id = h.id AND NOT t.is_void),
         (SELECT max(t.created_at) FROM transactions t WHERE t.household_id = h.id),
         p.code, p.name
    FROM households h
    LEFT JOIN subscriptions s ON s.household_id = h.id AND s.is_current
    LEFT JOIN subscription_plans p ON p.id = s.plan_id
   ORDER BY h.created_at DESC
$$
"""

MEMBERSHIPS = """
CREATE FUNCTION ffm_admin_memberships()
RETURNS TABLE (user_id uuid, household_id uuid, role_code varchar, status varchar)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT m.user_id, m.household_id, r.code, m.status
    FROM household_members m JOIN roles r ON r.id = m.role_id
$$
"""

AUDIT = """
CREATE FUNCTION ffm_admin_audit(lim integer, skip integer)
RETURNS TABLE (id bigint, created_at timestamptz, action varchar, actor_user_id uuid,
               actor_type varchar, household_id uuid, entity_type varchar, ip inet)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT a.id, a.created_at, a.action, a.actor_user_id, a.actor_type, a.household_id,
         a.entity_type, a.ip
    FROM audit_logs a
   WHERE a.household_id IS NULL OR a.actor_type = 'PLATFORM_ADMIN'
   ORDER BY a.id DESC
   LIMIT lim OFFSET skip
$$
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform", "0001_initial"),
        ("subscriptions", "0003_rls"),
        ("ledger", "0004_project_links_rls"),
        ("audit", "0002_audit_rls"),
    ]

    operations = [
        household_rls("support_access_grants"),
        owner_read("household_members"),
        owner_read("roles"),
        owner_read("transactions"),
        owner_read("audit_logs"),
        migrations.RunSQL(
            sql=[HOUSEHOLDS, MEMBERSHIPS, AUDIT],
            reverse_sql=[
                "DROP FUNCTION IF EXISTS ffm_admin_households()",
                "DROP FUNCTION IF EXISTS ffm_admin_memberships()",
                "DROP FUNCTION IF EXISTS ffm_admin_audit(integer, integer)",
            ],
        ),
    ]
