from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.views import TenantAPIView
from apps.households.access import HouseholdScopedMixin

from . import entitlements, upgrades
from .models import Plan, UpgradeRequest


class SubscriptionView(HouseholdScopedMixin, APIView):
    """Plan, limits and what is used now (Settings -> Plan & usage)."""

    required_permissions = {"GET": "household.view"}

    @extend_schema(operation_id="household_subscription", responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        return Response(entitlements.summary(request.household))


class PublicPlansView(TenantAPIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="plans_public", responses=OpenApiTypes.OBJECT)
    def get(self, request):
        from apps.platform.views import plan_json

        plans = Plan.objects.filter(is_public=True).prefetch_related("features")
        return Response([plan_json(p) for p in plans])


# ---- Upgrading from Free (request + Super Admin approval) -------------------------


class UpgradeRequestSerializer(serializers.ModelSerializer):
    plan_code = serializers.CharField(source="plan.code", read_only=True)
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    period_label = serializers.CharField(source="get_billing_period_display", read_only=True)

    class Meta:
        model = UpgradeRequest
        fields = [
            "id",
            "plan_code",
            "plan_name",
            "billing_period",
            "period_label",
            "amount",
            "status",
            "status_label",
            "requested_by_name",
            "contact_phone",
            "note",
            "admin_note",
            "period_end",
            "created_at",
            "decided_at",
        ]


class UpgradeInput(serializers.Serializer):
    plan_code = serializers.SlugField()
    billing_period = serializers.ChoiceField(choices=UpgradeRequest.Period.choices)
    contact_phone = serializers.RegexField(
        r"^[0-9+ -]{7,20}$", required=False, allow_blank=True, default=""
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class UpgradeRequestListView(HouseholdScopedMixin, APIView):
    """The household's requests (latest first) and how to pay."""

    required_permissions = {"GET": "household.view", "POST": "subscription.manage"}

    @extend_schema(operation_id="upgrade_requests_list", responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        rows = UpgradeRequest.objects.select_related("plan").filter(household=request.household)[
            :10
        ]
        return Response(
            {
                "requests": UpgradeRequestSerializer(rows, many=True).data,
                "how_to_pay": upgrades.how_to_pay(),
            }
        )

    @extend_schema(request=UpgradeInput, responses={201: UpgradeRequestSerializer})
    def post(self, request, household_id):
        body = UpgradeInput(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        plan = generics.get_object_or_404(Plan, code=d["plan_code"])
        req = upgrades.request_upgrade(
            request=request,
            plan=plan,
            period=d["billing_period"],
            note=d["note"],
            phone=d["contact_phone"],
        )
        return Response(UpgradeRequestSerializer(req).data, status=status.HTTP_201_CREATED)


class UpgradeRequestCancelView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "subscription.manage"}

    @extend_schema(request=None, responses=UpgradeRequestSerializer)
    def post(self, request, household_id, request_id):
        req = generics.get_object_or_404(
            UpgradeRequest.objects.select_related("plan").filter(household=request.household),
            pk=request_id,
        )
        return Response(UpgradeRequestSerializer(upgrades.cancel(request=request, req=req)).data)
