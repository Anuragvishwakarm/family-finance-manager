"""
Row-Level Security for categories and payment methods, a "same household"
rule for subcategories, and the default list for households that already exist.
"""

from django.db import migrations

from apps.core.rls import household_rls


def seed_existing_households(apps, schema_editor):
    from apps.catalog.defaults import seed_defaults

    Category = apps.get_model("catalog", "Category")
    PaymentMethod = apps.get_model("catalog", "PaymentMethod")
    with schema_editor.connection.cursor() as cursor:
        # The migration user owns the table, so for this one statement we let
        # it see every household (FORCE is switched back on straight after,
        # inside the same transaction).
        cursor.execute("ALTER TABLE households NO FORCE ROW LEVEL SECURITY")
        cursor.execute("SELECT id, created_by_id FROM households")
        rows = cursor.fetchall()
        cursor.execute("ALTER TABLE households FORCE ROW LEVEL SECURITY")
        for household_id, created_by_id in rows:
            cursor.execute("SELECT set_config('app.household_id', %s, true)", [str(household_id)])
            if not Category.objects.filter(household_id=household_id).exists():
                seed_defaults(
                    household_id,
                    created_by_id,
                    category_model=Category,
                    method_model=PaymentMethod,
                )
        cursor.execute("SELECT set_config('app.household_id', '', true)")


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial"), ("households", "0004_invitations_people_rls")]

    operations = [
        household_rls("categories"),
        household_rls("payment_methods"),
        migrations.RunSQL(
            sql=(
                "ALTER TABLE categories ADD CONSTRAINT categories_parent_same_household "
                "FOREIGN KEY (parent_id, household_id) REFERENCES categories (id, household_id)"
            ),
            reverse_sql="ALTER TABLE categories DROP CONSTRAINT categories_parent_same_household",
        ),
        migrations.RunPython(seed_existing_households, migrations.RunPython.noop),
    ]
