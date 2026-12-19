from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.households.access import HouseholdScopedMixin

from .models import Notification, NotificationPreference
from .services import settle_stale
from .types import BY_CODE, TYPES


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "type", "title", "body", "link", "read_at", "created_at"]


class NotificationListView(HouseholdScopedMixin, generics.ListAPIView):
    """Your own notifications in this household, newest first (?unread=true)."""

    serializer_class = NotificationSerializer
    queryset = Notification.objects.all()
    required_permissions = {"GET": "household.view"}

    def get_queryset(self):
        qs = super().get_queryset().filter(user=self.request.user)
        if self.request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    def list(self, request, *args, **kwargs):
        settle_stale(request.household, request.user)
        response = super().list(request, *args, **kwargs)
        response.data["unread"] = (
            super().get_queryset().filter(user=request.user, read_at__isnull=True).count()
        )
        return response


class MarkReadView(HouseholdScopedMixin, APIView):
    """Mark one notification (or, without an id, all of yours) as read."""

    required_permissions = {"POST": "household.view"}

    @extend_schema(
        request=None,
        responses=inline_serializer("MarkRead", {"updated": serializers.IntegerField()}),
    )
    def post(self, request, household_id, notification_id=None):
        qs = Notification.objects.filter(
            household=request.household, user=request.user, read_at__isnull=True
        )
        if notification_id:
            qs = qs.filter(pk=notification_id)
        return Response({"updated": qs.update(read_at=timezone.now())})


class PreferenceSerializer(serializers.Serializer):
    type = serializers.CharField()
    label = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    in_app = serializers.BooleanField()
    email = serializers.BooleanField()


class PreferencesView(HouseholdScopedMixin, APIView):
    """
    Your own reminder choices in this household (design 2.15). Every member may
    change their own; nobody can change anyone else's.
    """

    required_permissions = {"GET": "household.view", "PUT": "household.view"}

    def _rows(self, request):
        from .services import preferences, wants

        prefs = preferences(request.household, [request.user.pk])
        rows = []
        for t in TYPES:
            in_app, email = wants(prefs, request.user.pk, t.code)
            rows.append(
                {
                    "type": t.code,
                    "label": t.label,
                    "description": t.description,
                    "in_app": in_app,
                    "email": email,
                }
            )
        return rows

    @extend_schema(responses=PreferenceSerializer(many=True))
    def get(self, request, household_id):
        return Response(self._rows(request))

    @extend_schema(
        request=PreferenceSerializer(many=True), responses=PreferenceSerializer(many=True)
    )
    def put(self, request, household_id):
        data = PreferenceSerializer(data=request.data, many=True)
        data.is_valid(raise_exception=True)
        for row in data.validated_data:
            if row["type"] not in BY_CODE:
                raise ValidationError({"type": [f"Unknown reminder type {row['type']}."]})
            NotificationPreference.objects.update_or_create(
                household=request.household,
                user=request.user,
                type=row["type"],
                defaults={"in_app": row["in_app"], "email": row["email"]},
            )
        return Response(self._rows(request))
