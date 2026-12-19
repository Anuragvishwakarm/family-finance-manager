from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "action",
            "actor_user_id",
            "actor_name",
            "actor_type",
            "entity_type",
            "entity_id",
            "changes",
            "created_at",
        ]

    def get_actor_name(self, obj) -> str | None:
        return (self.context.get("actor_names") or {}).get(obj.actor_user_id)
