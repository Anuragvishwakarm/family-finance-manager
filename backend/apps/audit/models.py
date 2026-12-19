"""
The audit log: an append-only diary of important actions (design part 11).

"Append-only" is enforced by the database: the app's database user may INSERT
and SELECT rows here, but never UPDATE or DELETE them (see core.db_roles).
"""

from django.db import models


class AuditLog(models.Model):
    class ActorType(models.TextChoices):
        USER = "USER", "User"
        PLATFORM_ADMIN = "PLATFORM_ADMIN", "Platform admin"
        SYSTEM = "SYSTEM", "System"

    id = models.BigAutoField(primary_key=True)
    # Plain UUID columns (not foreign keys): the log must survive even if the
    # household or user is later deleted, and it never blocks those deletes.
    household_id = models.UUIDField(null=True, blank=True)
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_type = models.CharField(max_length=20, choices=ActorType.choices, default=ActorType.USER)
    action = models.CharField(max_length=64)
    entity_type = models.CharField(max_length=64, blank=True)
    entity_id = models.CharField(max_length=64, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "audit_logs"
        indexes = [
            models.Index(fields=["household_id", "-created_at"], name="audit_household_time_idx"),
            models.Index(fields=["entity_type", "entity_id"], name="audit_entity_idx"),
        ]

    def __str__(self):
        return f"{self.action} {self.entity_type}:{self.entity_id}"
