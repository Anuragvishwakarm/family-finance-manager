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
    dependencies = [("projects", "0001_initial"), ("catalog", "0003_home_maintenance")]

    operations = [
        household_rls("contractors"),
        household_rls("projects"),
        household_rls("project_cost_lines"),
        household_rls("project_milestones"),
        same_household(
            "projects", "projects_contractor_same_household", "contractor_id", "contractors"
        ),
        same_household("projects", "projects_category_same_household", "category_id", "categories"),
        same_household("projects", "projects_sub_same_household", "subcategory_id", "categories"),
        same_household(
            "project_cost_lines", "prj_lines_project_same_household", "project_id", "projects"
        ),
        same_household(
            "project_milestones", "prj_ms_project_same_household", "project_id", "projects"
        ),
    ]
