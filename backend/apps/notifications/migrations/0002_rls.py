"""
Notifications: a row belongs to one household AND one person. You can read
and mark only your own; anyone in the household may create one for another
member (alerts), which is why WITH CHECK only looks at the household.
"""

from django.db import migrations

from apps.core.rls import CURRENT_HOUSEHOLD, CURRENT_USER, enable_rls


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]

    operations = [
        enable_rls(
            "notifications",
            using=f"household_id = {CURRENT_HOUSEHOLD} AND user_id = {CURRENT_USER}",
            with_check=f"household_id = {CURRENT_HOUSEHOLD}",
        )
    ]
