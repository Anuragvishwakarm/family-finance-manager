from django.apps import AppConfig
from django.db.models.signals import post_migrate


class HouseholdsConfig(AppConfig):
    name = "apps.households"
    label = "households"
    verbose_name = "Households, Members & Permissions"

    def ready(self):
        from .catalog import sync_permissions

        post_migrate.connect(sync_permissions, sender=self, dispatch_uid="households.sync_perms")
