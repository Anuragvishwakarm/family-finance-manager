from django.apps import AppConfig


class RecurringConfig(AppConfig):
    name = "apps.recurring"
    label = "recurring"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.notifications.services import register_stale_check

        from .services import due_alerts_resolved

        register_stale_check("recurring.due", due_alerts_resolved)
