"""
Audit entries are visible only inside their own household. Entries with no
household (for example a login) can be written but are never readable by the
app; only platform tooling (Phase 13) will read them.
"""

from django.db import migrations

from apps.core.rls import CURRENT_HOUSEHOLD, enable_rls


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [
        enable_rls(
            "audit_logs",
            using=f"household_id = {CURRENT_HOUSEHOLD}",
            with_check=f"household_id IS NULL OR household_id = {CURRENT_HOUSEHOLD}",
        ),
    ]
