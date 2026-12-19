"""Repeating payments API (design 2.14)."""

from datetime import date, timedelta

from django.db.models import Min, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.households.access import HouseholdScopedMixin
from apps.ledger.serializers import household_today

from . import services
from .models import RecurringRule, UpcomingItem
from .serializers import ConfirmSerializer, RuleSerializer, RuleWriteSerializer, UpcomingSerializer

RULES = RecurringRule.objects.select_related(
    "category", "subcategory", "payment_method", "paid_by_person"
)


def _can_see(request) -> bool:
    m = request.membership
    return m.has_perm("recurring.manage") or m.has_perm("recurring.confirm")


def _targets(request) -> list[str]:
    """Expense rules need expense.view, income rules income.view."""
    m = request.membership
    return [t for t, perm in services.VIEW_PERM.items() if m.has_perm(perm)]


def _require(request, *perms):
    missing = [p for p in perms if not request.membership.has_perm(p)]
    if missing:
        raise PermissionDenied(f"You need the {missing[0]} permission for this.")


def _rules(request):
    if not _can_see(request):
        raise PermissionDenied("You cannot see repeating payments.")
    return RULES.filter(household=request.household, target_type__in=_targets(request)).annotate(
        next_due=Min("items__due_date", filter=Q(items__status=UpcomingItem.Status.UPCOMING))
    )


def _date(request, key, default):
    raw = request.query_params.get(key)
    if not raw:
        return default
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({key: ["Use the format YYYY-MM-DD."]}) from None


def _refresh(request) -> date:
    """Top up the forecast on read, like bills (the nightly job does the same)."""
    today = household_today(request.household)
    services.generate_all(request.household, today)
    return today


class RuleListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = RuleSerializer
    queryset = RecurringRule.objects.none()
    pagination_class = None
    required_permissions = {"GET": "household.view", "POST": "recurring.manage"}

    def get_queryset(self):
        return _rules(self.request)

    def list(self, request, *args, **kwargs):
        _refresh(request)
        return super().list(request, *args, **kwargs)

    @extend_schema(request=RuleWriteSerializer, responses={201: RuleSerializer})
    def create(self, request, *args, **kwargs):
        writer = RuleWriteSerializer(
            data=request.data,
            target=request.data.get("target_type"),
            context=self.get_serializer_context(),
        )
        writer.is_valid(raise_exception=True)
        data = dict(writer.validated_data)
        data.pop("version", None)
        _require(request, services.VIEW_PERM[data["target_type"]])
        rule = services.create(request=request, data=data, today=household_today(request.household))
        return Response(RuleSerializer(_rules(request).get(pk=rule.pk)).data, status=201)


class RuleDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = RuleSerializer
    queryset = RecurringRule.objects.none()
    lookup_url_kwarg = "rule_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "household.view", "PATCH": "recurring.manage"}

    def get_queryset(self):
        return _rules(self.request)

    @extend_schema(request=RuleWriteSerializer, responses=RuleSerializer)
    def partial_update(self, request, *args, **kwargs):
        rule = self.get_object()
        writer = RuleWriteSerializer(
            rule, data=request.data, partial=True, context=self.get_serializer_context()
        )
        writer.is_valid(raise_exception=True)
        data = dict(writer.validated_data)
        version = data.pop("version", None)
        services.update(
            request=request,
            rule=rule,
            data=data,
            version=version,
            today=household_today(request.household),
        )
        return Response(RuleSerializer(self.get_queryset().get(pk=rule.pk)).data)


class RuleActionView(HouseholdScopedMixin, APIView):
    """POST …/recurring-rules/{id}/pause | resume | end."""

    required_permissions = {"POST": "recurring.manage"}
    action = ""

    @extend_schema(request=None, responses=RuleSerializer)
    def post(self, request, household_id, rule_id):
        rule = generics.get_object_or_404(_rules(request), pk=rule_id)
        fn = {"pause": services.pause, "resume": services.resume, "end": services.end}[self.action]
        fn(request=request, rule=rule, today=household_today(request.household))
        return Response(RuleSerializer(_rules(request).get(pk=rule.pk)).data)


class UpcomingListView(HouseholdScopedMixin, generics.ListAPIView):
    """
    What is due: by default everything still waiting (even if late) plus the
    next 35 days. ?status=all shows confirmed and skipped too.
    """

    serializer_class = UpcomingSerializer
    queryset = UpcomingItem.objects.none()
    pagination_class = None
    required_permissions = {"GET": "household.view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("from", date),
            OpenApiParameter("to", date),
            OpenApiParameter("status", str, enum=["UPCOMING", "CONFIRMED", "SKIPPED", "all"]),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        request = self.request
        if not _can_see(request):
            raise PermissionDenied("You cannot see repeating payments.")
        today = _refresh(request)
        qs = UpcomingItem.objects.filter(
            household=request.household, rule__target_type__in=_targets(request)
        ).select_related("rule", "rule__category")
        start = _date(request, "from", None)
        end = _date(request, "to", today + timedelta(days=services.AHEAD_DAYS))
        if start:
            qs = qs.filter(due_date__gte=start)
        qs = qs.filter(due_date__lte=end)
        wanted = request.query_params.get("status", "UPCOMING")
        if wanted != "all":
            qs = qs.filter(status=wanted)
        return qs


def _item(request, item_id) -> UpcomingItem:
    if not _can_see(request):
        raise PermissionDenied("You cannot see repeating payments.")
    return generics.get_object_or_404(
        UpcomingItem.objects.filter(
            household=request.household, rule__target_type__in=_targets(request)
        ).select_related("rule"),
        pk=item_id,
    )


class ConfirmView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "recurring.confirm"}

    @extend_schema(request=ConfirmSerializer, responses=UpcomingSerializer)
    def post(self, request, household_id, item_id):
        item = _item(request, item_id)
        _require(request, services.ADD_PERM[item.rule.target_type])
        data = ConfirmSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        v = dict(data.validated_data)
        overrides = {"payment_method": v["payment_method"]} if "payment_method" in v else {}
        item = services.confirm(
            request=request,
            item=item,
            amount=v.get("amount"),
            txn_date=v.get("txn_date"),
            overrides=overrides,
        )
        return Response(UpcomingSerializer(item).data, status=status.HTTP_200_OK)


class SkipView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "recurring.confirm"}

    @extend_schema(request=None, responses=UpcomingSerializer)
    def post(self, request, household_id, item_id):
        item = services.skip(request=request, item=_item(request, item_id))
        return Response(UpcomingSerializer(item).data)
