"""
Lock the new tables to their household, give existing households' built-in
roles the new switches, and add the "accounts.max" plan limit.
"""

from django.db import migrations

from apps.core.rls import household_rls


def same_household(table, name, column, ref):
    return migrations.RunSQL(
        sql=(
            f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({column}, household_id) "
            f"REFERENCES {ref} (id, household_id)"
        ),
        reverse_sql=f"ALTER TABLE {table} DROP CONSTRAINT {name}",
    )


NEW_PERMISSIONS = [
    ("account.view", "account", "See money accounts and balances"),
    ("account.manage", "account", "Add and change accounts, record transfers"),
]
GRANTS = {
    "admin": ["account.view", "account.manage"],
    "member": ["account.view"],
    "viewer": ["account.view"],
}


def grant_sql():
    # Runs as the table owner. Built-in roles of EVERY household get the
    # switches, so RLS is relaxed for these two statements only.
    values = ", ".join(f"(gen_random_uuid(), '{c}', '{m}', '{d}')" for c, m, d in NEW_PERMISSIONS)
    sql = [
        f"INSERT INTO permissions (id, code, module, description) VALUES {values} "  # nosec B608
        "ON CONFLICT (code) DO NOTHING",
        "ALTER TABLE roles NO FORCE ROW LEVEL SECURITY",
        "ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY",
    ]
    for role, codes in GRANTS.items():
        in_list = ", ".join(f"'{c}'" for c in codes)
        sql.append(
            "INSERT INTO role_permissions (id, role_id, permission_id) "  # nosec B608
            "SELECT gen_random_uuid(), r.id, p.id FROM roles r JOIN permissions p "
            f"ON p.code IN ({in_list}) WHERE r.code = '{role}' AND r.is_system "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    sql += [
        # Run the deferred foreign-key checks now: Postgres refuses ALTER TABLE
        # while they are still pending in this transaction.
        "SET CONSTRAINTS ALL IMMEDIATE",
        "ALTER TABLE roles FORCE ROW LEVEL SECURITY",
        "ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY",
    ]
    return sql


def add_plan_limit(apps, schema_editor):
    Plan = apps.get_model("subscriptions", "Plan")
    PlanFeature = apps.get_model("subscriptions", "PlanFeature")
    for plan in Plan.objects.all():
        PlanFeature.objects.get_or_create(
            plan=plan,
            code="accounts.max",
            defaults={"enabled": True, "limit": 10 if plan.is_default else None},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("moneyaccounts", "0001_initial"),
        ("households", "0007_privacy_deletion"),
        ("subscriptions", "0003_rls"),
    ]

    operations = [
        household_rls("money_accounts"),
        household_rls("account_transfers"),
        same_household(
            "money_accounts", "money_accounts_holder_same_household", "holder_id", "family_people"
        ),
        same_household(
            "account_transfers",
            "acct_transfer_from_same_household",
            "from_account_id",
            "money_accounts",
        ),
        same_household(
            "account_transfers",
            "acct_transfer_to_same_household",
            "to_account_id",
            "money_accounts",
        ),
        migrations.RunSQL(grant_sql(), migrations.RunSQL.noop),
        migrations.RunPython(add_plan_limit, migrations.RunPython.noop),
    ]
