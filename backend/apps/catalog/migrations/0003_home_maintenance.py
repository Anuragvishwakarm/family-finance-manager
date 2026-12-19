"""Phase 10: a "Home maintenance" expense category for home projects, added to
households that already exist (new households get it from defaults.py)."""

from django.db import migrations


def add_home_maintenance(apps, schema_editor):
    from apps.catalog.defaults import HOME_MAINTENANCE

    Category = apps.get_model("catalog", "Category")
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("ALTER TABLE households NO FORCE ROW LEVEL SECURITY")
        cursor.execute("SELECT id, created_by_id FROM households")
        rows = cursor.fetchall()
        cursor.execute("ALTER TABLE households FORCE ROW LEVEL SECURITY")
        for household_id, created_by_id in rows:
            cursor.execute("SELECT set_config('app.household_id', %s, true)", [str(household_id)])
            exists = Category.objects.filter(
                household_id=household_id,
                kind="EXPENSE",
                parent__isnull=True,
                name="Home maintenance",
            ).exists()
            if exists or not Category.objects.filter(household_id=household_id).exists():
                continue
            parent = Category.objects.create(
                household_id=household_id,
                kind="EXPENSE",
                name="Home maintenance",
                icon="hammer",
                colour="#B45309",
                default_nature="EXTRA",
                sort_order=25,
                created_by_id=created_by_id,
            )
            for i, name in enumerate(HOME_MAINTENANCE):
                Category.objects.create(
                    household_id=household_id,
                    parent=parent,
                    kind="EXPENSE",
                    name=name,
                    default_nature="EXTRA",
                    sort_order=i * 10,
                    created_by_id=created_by_id,
                )
        cursor.execute("SELECT set_config('app.household_id', '', true)")


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_rls_and_defaults")]

    operations = [migrations.RunPython(add_home_maintenance, migrations.RunPython.noop)]
