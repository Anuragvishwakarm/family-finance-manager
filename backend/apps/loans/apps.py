from django.apps import AppConfig


class LoansConfig(AppConfig):
    name = "apps.loans"
    label = "loans"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from apps.notifications.services import register_stale_check

        from .services import emi_alerts_resolved

        register_stale_check("loan.emi_due", emi_alerts_resolved)
