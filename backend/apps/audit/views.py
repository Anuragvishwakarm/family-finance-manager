from rest_framework import generics

from apps.accounts.models import User
from apps.households.access import HouseholdScopedMixin

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogListView(HouseholdScopedMixin, generics.ListAPIView):
    """GET /households/{id}/audit-logs: the household's activity log (audit.view)."""

    serializer_class = AuditLogSerializer
    required_permissions = {"GET": "audit.view"}

    def get_queryset(self):
        return AuditLog.objects.filter(household_id=self.request.household.id).order_by(
            "-created_at", "-id"
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        page = getattr(self, "_page_ids", None)
        context["actor_names"] = page or {}
        return context

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        ids = {row.actor_user_id for row in page or [] if row.actor_user_id}
        self._page_ids = dict(User.objects.filter(pk__in=ids).values_list("pk", "full_name"))
        return page
