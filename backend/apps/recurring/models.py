"""
Repeating payments (design 2.14). A rule says "Maid salary, ₹4,000, every month
on the 1st". The nightly job turns it into Upcoming items about 35 days ahead.
An upcoming item is only a reminder: it is never money and never in a total.
When someone confirms it, the real income or expense entry is created then.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import HouseholdOwnedModel


class RecurringRule(HouseholdOwnedModel):
    class Target(models.TextChoices):
        EXPENSE = "EXPENSE", "Expense"
        INCOME = "INCOME", "Income"

    class Frequency(models.TextChoices):
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"
        MONTHLY = "MONTHLY", "Monthly"
        YEARLY = "YEARLY", "Yearly"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"
        ENDED = "ENDED", "Ended"

    target_type = models.CharField(max_length=10, choices=Target.choices)
    # The template for the entry it creates (design keeps it as JSON; plain
    # columns let the database check every id belongs to this household).
    description = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    amount_varies = models.BooleanField(default=False)  # e.g. electricity: ask each time
    category = models.ForeignKey("catalog.Category", on_delete=models.PROTECT, related_name="+")
    subcategory = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    paid_by_person = models.ForeignKey(
        "households.FamilyPerson", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    nature = models.CharField(max_length=10, blank=True)  # expenses: REGULAR / EXTRA

    frequency = models.CharField(max_length=10, choices=Frequency.choices)
    interval = models.PositiveSmallIntegerField(default=1)  # every 2 months = 2
    by_weekday = models.PositiveSmallIntegerField(null=True, blank=True)  # 0 = Monday
    by_month_day = models.PositiveSmallIntegerField(null=True, blank=True)  # 1..31
    by_month = models.PositiveSmallIntegerField(null=True, blank=True)  # yearly: 1..12
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    remind_days_before = models.PositiveSmallIntegerField(null=True, blank=True)
    # Items exist up to this day. Resuming moves it to "yesterday", so nothing
    # is ever created for the paused weeks.
    generated_until = models.DateField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "recurring_rules"
        ordering = ["status", "description"]
        indexes = [models.Index(fields=["household", "status"], name="recurring_household_status")]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="recurring_amount_positive"),
            models.CheckConstraint(
                condition=Q(interval__gte=1, interval__lte=36), name="recurring_interval_range"
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=models.F("start_date")),
                name="recurring_end_after_start",
            ),
        ]

    def __str__(self):
        return self.description


class UpcomingItem(HouseholdOwnedModel):
    class Status(models.TextChoices):
        UPCOMING = "UPCOMING", "Upcoming"
        CONFIRMED = "CONFIRMED", "Confirmed"
        SKIPPED = "SKIPPED", "Skipped"

    rule = models.ForeignKey(RecurringRule, on_delete=models.CASCADE, related_name="items")
    due_date = models.DateField()
    expected_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.UPCOMING)
    transaction = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    acted_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    acted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "upcoming_items"
        ordering = ["due_date", "created_at"]
        indexes = [
            models.Index(fields=["household", "status", "due_date"], name="upcoming_household_due")
        ]
        constraints = [
            # The nightly job can run twice safely (TC-REC-02).
            models.UniqueConstraint(fields=["rule", "due_date"], name="upcoming_rule_due_uniq")
        ]
