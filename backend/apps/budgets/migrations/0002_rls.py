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


class Migration(migrations.Migration):
    dependencies = [("budgets", "0001_initial"), ("catalog", "0002_rls_and_defaults")]

    operations = [
        household_rls("budgets"),
        household_rls("budget_lines"),
        household_rls("budget_alert_events"),
        same_household(
            "budget_lines", "budget_lines_budget_same_household", "budget_id", "budgets"
        ),
        same_household(
            "budget_lines", "budget_lines_category_same_household", "category_id", "categories"
        ),
    ]
