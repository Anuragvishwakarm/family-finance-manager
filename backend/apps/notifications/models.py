"""
In-app notifications (design 5.8). Phase 8 creates them for budget alerts and
overdue bills; Phase 12 adds email delivery and preferences.
"""

from django.conf import settings
from django.db import models

from apps.core.models import UUIDModel


class Notification(UUIDModel):
    household = models.ForeignKey(
        "households.Household", on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    type = models.CharField(max_length=40)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=500, blank=True)
    link = models.CharField(max_length=300, blank=True)
    # Stops the same alert being created twice (e.g. "bill-overdue:<id>").
    dedupe_key = models.CharField(max_length=120)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "user", "dedupe_key"], name="notifications_dedupe_uniq"
            )
        ]
        indexes = [models.Index(fields=["user", "household", "read_at"])]


class NotificationPreference(models.Model):
    """One person's choice for one kind of reminder in one household (design 5.8)."""

    household = models.ForeignKey(
        "households.Household", on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    type = models.CharField(max_length=40)
    in_app = models.BooleanField(default=True)
    email = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notification_preferences"
        constraints = [
            models.UniqueConstraint(
                fields=["household", "user", "type"], name="notification_pref_uniq"
            )
        ]

    def __str__(self):
        return f"{self.type}: app={self.in_app} email={self.email}"
