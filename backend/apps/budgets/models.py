"""
Budgets (design 2.8, 5.4, 10.7): a monthly or yearly plan, optionally with an
overall limit, and one line per category. Actual spending is always computed
from the ledger, never stored.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import HouseholdOwnedModel


class Budget(HouseholdOwnedModel):
    class PeriodType(models.TextChoices):
        MONTH = "MONTH", "Month"
        YEAR = "YEAR", "Year"

    class YearBasis(models.TextChoices):
        FY = "FY", "Financial year"
        CALENDAR = "CALENDAR", "Calendar year"

    period_type = models.CharField(max_length=10, choices=PeriodType.choices)
    period_start = models.DateField()
    year_basis = models.CharField(max_length=10, choices=YearBasis.choices, blank=True)
    overall_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    name = models.CharField(max_length=80, blank=True)

    class Meta:
        db_table = "budgets"
        ordering = ["-period_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "period_type", "period_start"], name="budgets_one_per_period"
            ),
            models.UniqueConstraint(fields=["id", "household"], name="budgets_id_household_uniq"),
            models.CheckConstraint(
                condition=Q(overall_amount__isnull=True) | Q(overall_amount__gt=0),
                name="budgets_overall_positive",
            ),
        ]


class BudgetLine(HouseholdOwnedModel):
    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="lines")
    category = models.ForeignKey("catalog.Category", on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "budget_lines"
        constraints = [
            models.UniqueConstraint(
                fields=["budget", "category"], name="budget_lines_one_per_category"
            ),
            models.UniqueConstraint(
                fields=["id", "household"], name="budget_lines_id_household_uniq"
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="budget_lines_amount_positive"),
        ]


class BudgetAlertEvent(HouseholdOwnedModel):
    """Remembers that a threshold already alerted, so it fires only once per period."""

    budget = models.ForeignKey(Budget, on_delete=models.CASCADE, related_name="alert_events")
    line = models.ForeignKey(
        BudgetLine, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    threshold = models.PositiveSmallIntegerField()
    triggered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "budget_alert_events"
        constraints = [
            models.UniqueConstraint(
                fields=["budget", "line", "threshold"],
                name="budget_alerts_once",
                nulls_distinct=False,  # the overall budget (line = NULL) also alerts only once
            )
        ]
