"""
Plans and subscriptions (design part 12). The subscription belongs to the
household, never to a person, and every household always has exactly one
current subscription. Limits are DATA (plan_features), so the Super Admin can
change them without a code change.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import UUIDModel


class Plan(UUIDModel):
    code = models.SlugField(max_length=30, unique=True)  # "free", "premium"
    name = models.CharField(max_length=60)
    description = models.CharField(max_length=300, blank=True)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_public = models.BooleanField(default=False)  # offered to households
    is_default = models.BooleanField(default=False)  # the plan everyone falls back to
    sort_order = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscription_plans"
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"], condition=Q(is_default=True), name="one_default_plan"
            )
        ]

    def __str__(self):
        return self.name


class PlanFeature(models.Model):
    """A switch (`enabled`) and, for counted things, a limit. No limit = unlimited."""

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="features")
    code = models.CharField(max_length=40)
    enabled = models.BooleanField(default=True)
    limit = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "plan_features"
        constraints = [models.UniqueConstraint(fields=["plan", "code"], name="plan_feature_uniq")]

    def __str__(self):
        return f"{self.plan_id}:{self.code}"


class Subscription(UUIDModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        TRIALING = "TRIALING", "Trial"
        PAST_DUE = "PAST_DUE", "Payment overdue"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    household = models.ForeignKey(
        "households.Household", on_delete=models.CASCADE, related_name="+"
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    is_current = models.BooleanField(default=True)
    current_period_start = models.DateField()
    current_period_end = models.DateField(null=True, blank=True)  # Free never ends
    changed_by_id = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscriptions"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["household"], condition=Q(is_current=True), name="one_current_subscription"
            )
        ]

    def __str__(self):
        return f"{self.household_id}: {self.plan_id} ({self.status})"


class UpgradeRequest(UUIDModel):
    """
    A household Admin asks for a paid plan. Until online payment is connected,
    the family pays by UPI or bank transfer and the Super Admin approves it,
    which moves the household to that plan for one month or one year.
    """

    class Period(models.TextChoices):
        MONTHLY = "MONTHLY", "Monthly"
        YEARLY = "YEARLY", "Yearly"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting for approval"
        APPROVED = "APPROVED", "Approved"
        DECLINED = "DECLINED", "Declined"
        CANCELLED = "CANCELLED", "Cancelled"

    household = models.ForeignKey(
        "households.Household", on_delete=models.CASCADE, related_name="+"
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    billing_period = models.CharField(max_length=8, choices=Period.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)  # price when asked
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    requested_by_id = models.UUIDField()
    requested_by_name = models.CharField(max_length=150, blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=300, blank=True)
    payment_reference = models.CharField(max_length=64, blank=True)  # UPI / UTR the admin saw
    admin_note = models.CharField(max_length=300, blank=True)
    decided_by_id = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscription_upgrade_requests"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["household"],
                condition=Q(status="PENDING"),
                name="one_pending_upgrade_request",
            ),
            models.CheckConstraint(condition=Q(amount__gte=0), name="upgrade_amount_positive"),
        ]
