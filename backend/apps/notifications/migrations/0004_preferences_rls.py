"""
Preferences are visible inside their household: the reminder code must read
other members' choices to know whom to alert. The API only ever lists and
changes the caller's own rows.
"""

from django.db import migrations

from apps.core.rls import household_rls


class Migration(migrations.Migration):
    dependencies = [("notifications", "0003_preferences")]

    operations = [household_rls("notification_preferences")]
