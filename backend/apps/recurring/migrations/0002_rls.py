from django.db import migrations

from apps.core.rls import household_rls


class Migration(migrations.Migration):
    dependencies = [("recurring", "0001_initial")]

    operations = [household_rls("recurring_rules"), household_rls("upcoming_items")]
