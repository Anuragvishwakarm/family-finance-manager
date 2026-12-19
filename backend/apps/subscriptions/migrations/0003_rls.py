"""Subscriptions are household data. Plans and features are public (no RLS)."""

from django.db import migrations

from apps.core.rls import household_rls, owner_read


class Migration(migrations.Migration):
    dependencies = [("subscriptions", "0002_plans_and_free_for_everyone")]

    operations = [household_rls("subscriptions"), owner_read("subscriptions")]
