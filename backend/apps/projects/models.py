"""
Home projects (design 2.10, 5.6, W9). A project has an estimate split into cost
lines and planned milestones. Its payments are ordinary EXPENSE rows in the
ledger tagged with the project, so project cost and category spend come from
the same rows and are never counted twice.
"""

from django.db import models
from django.db.models import Q

from apps.core.models import HouseholdOwnedModel


class Contractor(HouseholdOwnedModel):
    name = models.CharField(max_length=80)
    trade = models.CharField(max_length=60, blank=True)  # plumber, painter, mason
    phone = models.CharField(max_length=20, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "contractors"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["household", "name"], name="contractors_name_uniq"),
            models.UniqueConstraint(
                fields=["id", "household"], name="contractors_id_household_uniq"
            ),
        ]

    def __str__(self):
        return self.name


class Project(HouseholdOwnedModel):
    class Type(models.TextChoices):
        FURNITURE = "FURNITURE", "Furniture"
        PAINTING = "PAINTING", "Painting"
        PLUMBING = "PLUMBING", "Plumbing"
        CONSTRUCTION = "CONSTRUCTION", "Construction"
        WATERPROOFING = "WATERPROOFING", "Waterproofing"
        RENOVATION = "RENOVATION", "Renovation"
        ELECTRICAL = "ELECTRICAL", "Electrical"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        ON_HOLD = "ON_HOLD", "On hold"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    name = models.CharField(max_length=120)
    project_type = models.CharField(max_length=14, choices=Type.choices)
    contractor = models.ForeignKey(
        Contractor, on_delete=models.PROTECT, null=True, blank=True, related_name="projects"
    )
    category = models.ForeignKey("catalog.Category", on_delete=models.PROTECT, related_name="+")
    subcategory = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    estimated_budget = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    notes = models.CharField(max_length=500, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "projects"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["household", "status"])]
        constraints = [
            models.UniqueConstraint(fields=["id", "household"], name="projects_id_household_uniq"),
            models.CheckConstraint(
                condition=Q(estimated_budget__isnull=True) | Q(estimated_budget__gt=0),
                name="projects_budget_positive",
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True)
                | Q(start_date__isnull=True)
                | Q(end_date__gte=models.F("start_date")),
                name="projects_dates_order",
            ),
        ]

    def __str__(self):
        return self.name


class ProjectCostLine(HouseholdOwnedModel):
    class Type(models.TextChoices):
        MATERIAL = "MATERIAL", "Material"
        LABOUR = "LABOUR", "Labour"
        OTHER = "OTHER", "Other"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="cost_lines")
    line_type = models.CharField(max_length=10, choices=Type.choices)
    description = models.CharField(max_length=120)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=20, blank=True)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    estimated_amount = models.DecimalField(max_digits=14, decimal_places=2)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "project_cost_lines"
        ordering = ["sort_order", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["id", "household"], name="prj_lines_id_household_uniq"),
            models.CheckConstraint(condition=Q(estimated_amount__gte=0), name="prj_lines_amount"),
        ]

    def __str__(self):
        return self.description


class ProjectMilestone(HouseholdOwnedModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    name = models.CharField(max_length=120)
    due_date = models.DateField(null=True, blank=True)
    planned_amount = models.DecimalField(max_digits=14, decimal_places=2)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "project_milestones"
        ordering = ["sort_order", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["id", "household"], name="prj_ms_id_household_uniq"),
            models.CheckConstraint(condition=Q(planned_amount__gt=0), name="prj_ms_amount"),
        ]

    def __str__(self):
        return self.name
