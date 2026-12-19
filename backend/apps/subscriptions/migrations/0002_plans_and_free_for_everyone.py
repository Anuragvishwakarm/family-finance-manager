"""
Create the Free plan (the default, offered) and a Premium plan (not offered
yet), then put every existing household on Free. The migration runs as the
table owner, which may read all households (policy directory_owner).
"""

from django.db import migrations

from apps.subscriptions.features import FREE, PREMIUM


def seed(apps, schema_editor):
    Plan = apps.get_model("subscriptions", "Plan")
    PlanFeature = apps.get_model("subscriptions", "PlanFeature")
    Subscription = apps.get_model("subscriptions", "Subscription")
    Household = apps.get_model("households", "Household")
    free = Plan.objects.create(
        code="free",
        name="Free",
        description="Everything a family needs to track money together.",
        is_public=True,
        is_default=True,
        sort_order=1,
    )
    premium = Plan.objects.create(
        code="premium",
        name="Premium",
        description="More members, more households, unlimited exports. Not on sale yet.",
        price_monthly="99.00",
        price_yearly="999.00",
        is_public=False,
        sort_order=2,
    )
    for plan, values in ((free, FREE), (premium, PREMIUM)):
        PlanFeature.objects.bulk_create(
            PlanFeature(plan=plan, code=code, enabled=on, limit=limit)
            for code, (on, limit) in values.items()
        )
    for h in Household.objects.all():
        Subscription.objects.create(
            household_id=h.id,
            plan=free,
            current_period_start=h.created_at.date(),
            note="Every household starts on the Free plan.",
        )


class Migration(migrations.Migration):
    dependencies = [
        ("subscriptions", "0001_initial"),
        ("households", "0006_household_directory"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
