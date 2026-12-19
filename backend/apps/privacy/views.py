"""Privacy endpoints (DPDP Act 2023): notice details, data export, deletion."""

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.core.views import TenantAPIView
from apps.households.access import HouseholdScopedMixin
from apps.households.serializers import HouseholdSerializer

from . import services


class LegalView(TenantAPIView):
    """Public: which privacy notice is current, and who handles complaints."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(operation_id="legal_info", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response(
            {
                "privacy_version": settings.PRIVACY_NOTICE_VERSION,
                "deletion_grace_days": settings.DELETION_GRACE_DAYS,
                "data_location": "India",
                "grievance_officer": {
                    "name": settings.GRIEVANCE_OFFICER_NAME,
                    "email": settings.GRIEVANCE_OFFICER_EMAIL,
                    "address": settings.GRIEVANCE_OFFICER_ADDRESS,
                },
            }
        )


class HouseholdExportView(HouseholdScopedMixin, TenantAPIView):
    required_permissions = {"GET": "household.manage"}

    @extend_schema(
        operation_id="household_data_export", responses={(200, "application/zip"): bytes}
    )
    def get(self, request, household_id):
        data = services.export_household(request.household, request)
        stamp = timezone.localdate().isoformat()
        response = HttpResponse(data, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="family-finance-data-{stamp}.zip"'
        response["Cache-Control"] = "no-store"
        return response


class HouseholdDeleteRequestView(HouseholdScopedMixin, TenantAPIView):
    required_permissions = {"POST": "household.manage"}
    allowed_when_read_only = True  # a suspended household may still be deleted

    @extend_schema(
        operation_id="household_delete_request",
        request=inline_serializer("DeleteHousehold", {"confirm_name": serializers.CharField()}),
        responses=HouseholdSerializer,
    )
    def post(self, request, household_id):
        typed = str(request.data.get("confirm_name", "")).strip().casefold()
        if typed != request.household.name.strip().casefold():
            raise serializers.ValidationError(
                {"confirm_name": ["Type the household's name exactly to confirm."]}
            )
        household = services.request_household_deletion(request.household, request)
        return Response(
            HouseholdSerializer(
                household, context={"memberships": {household.id: request.membership}}
            ).data
        )


class HouseholdDeleteCancelView(HouseholdScopedMixin, TenantAPIView):
    required_permissions = {"POST": "household.manage"}
    allowed_when_read_only = True

    @extend_schema(
        operation_id="household_delete_cancel", request=None, responses=HouseholdSerializer
    )
    def post(self, request, household_id):
        household = services.cancel_household_deletion(request.household, request)
        return Response(
            HouseholdSerializer(
                household, context={"memberships": {household.id: request.membership}}
            ).data
        )


class MyDataView(TenantAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="me_data_export", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        response = Response(services.export_me(request.user))
        response["Content-Disposition"] = 'attachment; filename="my-account-data.json"'
        response["Cache-Control"] = "no-store"
        return response


class DeleteAccountView(TenantAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="me_delete_account",
        request=inline_serializer("DeleteAccount", {"password": serializers.CharField()}),
        responses=inline_serializer(
            "DeleteAccountResult", {"erase_on": serializers.DateTimeField()}
        ),
    )
    def post(self, request):
        erase_on = services.request_account_deletion(
            request.user, str(request.data.get("password", "")), request
        )
        from apps.accounts.sessions import clear_refresh_cookie

        response = Response({"erase_on": erase_on})
        clear_refresh_cookie(response)
        return response
