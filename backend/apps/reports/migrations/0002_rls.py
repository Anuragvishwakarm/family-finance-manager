from django.db import migrations

from apps.core.rls import household_rls


class Migration(migrations.Migration):
    dependencies = [("reports", "0001_initial")]

    operations = [household_rls("export_jobs")]
