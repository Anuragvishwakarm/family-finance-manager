from django.apps import AppConfig


class SupportConfig(AppConfig):
    name = "apps.support"
    label = "support"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.notifications.services import register_stale_check

        from .services import pending_alerts_resolved

        register_stale_check("support.pending", pending_alerts_resolved)
