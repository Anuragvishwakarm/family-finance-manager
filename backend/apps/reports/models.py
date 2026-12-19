"""Export jobs (design 5.8, W13). The file is kept for 7 days, then removed."""

from django.db import models

from apps.core.models import HouseholdOwnedModel


class ExportJob(HouseholdOwnedModel):
    class Format(models.TextChoices):
        PDF = "PDF", "PDF"
        XLSX = "XLSX", "Excel"
        CSV = "CSV", "CSV"

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Being prepared"
        DONE = "DONE", "Ready"
        FAILED = "FAILED", "Failed"
        EXPIRED = "EXPIRED", "Expired"

    report_type = models.CharField(max_length=40)
    title = models.CharField(max_length=120)
    format = models.CharField(max_length=4, choices=Format.choices)
    params = models.JSONField(default=dict)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.QUEUED)
    file_name = models.CharField(max_length=160, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    content = models.BinaryField(null=True, blank=True)
    size = models.PositiveIntegerField(default=0)
    row_count = models.PositiveIntegerField(default=0)
    finished_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "export_jobs"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["household", "created_at"])]
