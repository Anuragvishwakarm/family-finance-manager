from django.apps import AppConfig


class BillsConfig(AppConfig):
    name = "apps.bills"
    label = "bills"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.notifications.services import register_stale_check

        from .services import overdue_alerts_resolved

        register_stale_check("bill.overdue", overdue_alerts_resolved)
        register_stale_check("bill.due", overdue_alerts_resolved)
