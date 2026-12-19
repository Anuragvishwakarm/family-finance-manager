from django.db import migrations


def same_household(table, name, column, ref):
    return migrations.RunSQL(
        sql=(
            f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({column}, household_id) "
            f"REFERENCES {ref} (id, household_id)"
        ),
        reverse_sql=f"ALTER TABLE {table} DROP CONSTRAINT {name}",
    )


class Migration(migrations.Migration):
    dependencies = [("ledger", "0003_project_links"), ("projects", "0002_rls")]

    operations = [
        same_household("transactions", "txn_project_same_household", "project_id", "projects"),
        same_household(
            "transactions",
            "txn_prj_line_same_household",
            "project_cost_line_id",
            "project_cost_lines",
        ),
        same_household(
            "transactions",
            "txn_prj_ms_same_household",
            "project_milestone_id",
            "project_milestones",
        ),
    ]
