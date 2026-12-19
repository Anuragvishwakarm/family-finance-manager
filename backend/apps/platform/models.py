"""
Support access (design C1). The Super Admin never sees a family's money unless
the household's Admin says yes: read-only, for at most 72 hours, revocable, and
every page viewed is written to the household's own activity log.
"""

from django.db import models

from apps.core.models import UUIDModel

MAX_HOURS = 72


class SupportAccessGrant(UUIDModel):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Waiting for approval"
        ACTIVE = "ACTIVE", "Approved"
        REJECTED = "REJECTED", "Declined"
        REVOKED = "REVOKED", "Ended early"
        EXPIRED = "EXPIRED", "Expired"

    household = models.ForeignKey(
        "households.Household", on_delete=models.CASCADE, related_name="+"
    )
    requested_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    hours = models.PositiveSmallIntegerField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    views = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "support_access_grants"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(hours__isnull=True)
                | models.Q(hours__gte=1, hours__lte=MAX_HOURS),
                name="support_grant_hours_range",
            )
        ]

    def __str__(self):
        return f"{self.household_id} {self.status}"

    def live_status(self, now) -> str:
        if self.status == self.Status.ACTIVE and self.expires_at and self.expires_at <= now:
            return self.Status.EXPIRED
        return self.status
