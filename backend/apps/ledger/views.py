"""
Income, expenses, the combined transaction list and the dashboard numbers.

Income and expense endpoints are thin wrappers over one ledger service with
the flow class fixed (design 2.4 / 2.5).
"""

from datetime import date, timedelta

from django.db.models import Q, Sum
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.idempotency import IdempotentCreateMixin
from apps.core.pagination import StandardPagination
from apps.households.access import HouseholdScopedMixin

from . import calculations, services
from .access import can_edit, hidden_personal_exists, visible_flows, visible_transactions
from .models import FlowClass, Transaction
from .serializers import (
    DuplicateCheckSerializer,
    TransactionSerializer,
    TransactionWriteSerializer,
    VoidSerializer,
    household_today,
)

LIST_PARAMS = [
    OpenApiParameter("from", date),
    OpenApiParameter("to", date),
    OpenApiParameter("category", str, description="Category or subcategory id"),
    OpenApiParameter("payment_method", str),
    OpenApiParameter("account", str),
    OpenApiParameter("person", str),
    OpenApiParameter("scope", str, enum=["FAMILY", "PERSONAL"]),
    OpenApiParameter("nature", str, enum=["REGULAR", "EXTRA"]),
    OpenApiParameter("q", str, description="Search in description and reference"),
    OpenApiParameter("include_void", bool),
]


def _date_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({name: ["Use the format YYYY-MM-DD."]}) from None


def apply_filters(request, qs):
    p = request.query_params
    start, end = _date_param(request, "from"), _date_param(request, "to")
    if start:
        qs = qs.filter(txn_date__gte=start)
    if end:
        qs = qs.filter(txn_date__lte=end)
    if p.get("category"):
        qs = qs.filter(Q(category_id=p["category"]) | Q(subcategory_id=p["category"]))
    if p.get("payment_method"):
        qs = qs.filter(payment_method_id=p["payment_method"])
    if p.get("account"):
        qs = qs.filter(account_id=p["account"])
    if p.get("person"):
        qs = qs.filter(paid_by_person_id=p["person"])
    if p.get("scope") in ("FAMILY", "PERSONAL"):
        qs = qs.filter(scope=p["scope"])
    if p.get("nature") in ("REGULAR", "EXTRA"):
        qs = qs.filter(nature=p["nature"])
    if p.get("flow") in FlowClass.values:
        qs = qs.filter(flow_class=p["flow"])
    if p.get("q"):
        qs = qs.filter(Q(description__icontains=p["q"]) | Q(reference_no__icontains=p["q"]))
    if p.get("include_void") not in ("1", "true"):
        qs = qs.filter(is_void=False)
    return qs


class TotalPagination(StandardPagination):
    """Adds the total amount of ALL matching rows (not just this page)."""

    total = None

    def get_paginated_response(self, data):
        response = super().get_paginated_response(data)
        response.data["total_amount"] = self.total
        return response

    def get_paginated_response_schema(self, schema):
        schema = super().get_paginated_response_schema(schema)
        schema["properties"]["total_amount"] = {"type": "string", "example": "1250.00"}
        return schema


class _LedgerListCreateBase(HouseholdScopedMixin, generics.ListCreateAPIView):
    flow_class: str = ""
    pagination_class = TotalPagination
    queryset = Transaction.objects.none()

    def get_queryset(self):
        return apply_filters(self.request, visible_transactions(self.request, [self.flow_class]))

    def get_serializer_class(self):
        return TransactionSerializer

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)
        self.paginator.total = qs.filter(is_void=False).aggregate(t=Sum("amount"))["t"] or "0.00"
        return self.get_paginated_response(
            TransactionSerializer(page, many=True, context=self.get_serializer_context()).data
        )

    def create(self, request, *args, **kwargs):
        writer = TransactionWriteSerializer(
            data=request.data, flow_class=self.flow_class, context=self.get_serializer_context()
        )
        writer.is_valid(raise_exception=True)
        data = dict(writer.validated_data)
        data.pop("version", None)
        txn = services.create(request=request, flow_class=self.flow_class, data=data)
        return Response(
            TransactionSerializer(txn, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )


class _LedgerListCreateView(IdempotentCreateMixin, _LedgerListCreateBase):
    """Idempotency-Key is checked before the row is created."""


class _LedgerDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    flow_class: str = ""
    lookup_url_kwarg = "txn_id"
    http_method_names = ["get", "patch", "head", "options"]
    serializer_class = TransactionSerializer
    queryset = Transaction.objects.none()

    def get_queryset(self):
        return visible_transactions(self.request, [self.flow_class])

    def update(self, request, *args, **kwargs):
        txn = self.get_object()
        if not can_edit(request, txn):
            raise PermissionDenied("You can only change entries you added yourself.")
        writer = TransactionWriteSerializer(
            txn,
            data=request.data,
            partial=True,
            flow_class=self.flow_class,
            context=self.get_serializer_context(),
        )
        writer.is_valid(raise_exception=True)
        data = dict(writer.validated_data)
        version = data.pop("version", None)
        if "entry_mode" not in data:
            data["entry_mode"] = (
                Transaction.EntryMode.DETAILED if txn.entry_mode == "DETAILED" else txn.entry_mode
            )
        txn = services.update(request=request, txn=txn, data=data, version=version)
        return Response(TransactionSerializer(txn, context=self.get_serializer_context()).data)


class _LedgerVoidView(HouseholdScopedMixin, generics.GenericAPIView):
    flow_class: str = ""
    lookup_url_kwarg = "txn_id"
    serializer_class = VoidSerializer
    queryset = Transaction.objects.none()

    def get_queryset(self):
        return visible_transactions(self.request, [self.flow_class])

    @extend_schema(responses=TransactionSerializer)
    def post(self, request, *args, **kwargs):
        txn = self.get_object()
        if not can_edit(request, txn):
            raise PermissionDenied("You can only void entries you added yourself.")
        body = VoidSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        txn = services.void(request=request, txn=txn, reason=body.validated_data["reason"])
        return Response(TransactionSerializer(txn, context={"request": request}).data)


@extend_schema(parameters=LIST_PARAMS)
class IncomeListCreateView(_LedgerListCreateView):
    flow_class = FlowClass.INCOME
    required_permissions = {"GET": "income.view", "POST": "income.add"}

    @extend_schema(request=TransactionWriteSerializer, responses={201: TransactionSerializer})
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class IncomeDetailView(_LedgerDetailView):
    flow_class = FlowClass.INCOME
    required_permissions = {"GET": "income.view", "PATCH": "income.view"}

    @extend_schema(request=TransactionWriteSerializer, responses=TransactionSerializer)
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)


class IncomeVoidView(_LedgerVoidView):
    flow_class = FlowClass.INCOME
    required_permissions = {"POST": "income.view"}


@extend_schema(parameters=LIST_PARAMS)
class ExpenseListCreateView(_LedgerListCreateView):
    flow_class = FlowClass.EXPENSE
    required_permissions = {"GET": "expense.view", "POST": "expense.add"}

    @extend_schema(request=TransactionWriteSerializer, responses={201: TransactionSerializer})
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class ExpenseDetailView(_LedgerDetailView):
    flow_class = FlowClass.EXPENSE
    required_permissions = {"GET": "expense.view", "PATCH": "expense.view"}

    @extend_schema(request=TransactionWriteSerializer, responses=TransactionSerializer)
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)


class ExpenseVoidView(_LedgerVoidView):
    flow_class = FlowClass.EXPENSE
    required_permissions = {"POST": "expense.view"}


class DuplicateCheckView(HouseholdScopedMixin, APIView):
    """Warn before saving a probable duplicate. The person can still save."""

    required_permissions = {"POST": "expense.add"}

    @extend_schema(
        request=DuplicateCheckSerializer,
        responses=inline_serializer(
            "DuplicateCheckResult", {"duplicates": TransactionSerializer(many=True)}
        ),
    )
    def post(self, request, household_id):
        body = DuplicateCheckSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        matches = services.probable_duplicates(
            request=request,
            flow_class=FlowClass.EXPENSE,
            amount=d["amount"],
            category=d["category_id"],
            txn_date=d["txn_date"],
            reference_no=d["reference_no"],
        )
        visible = visible_transactions(request, [FlowClass.EXPENSE]).filter(
            pk__in=matches.values("pk")
        )[:5]
        return Response(
            {
                "duplicates": TransactionSerializer(
                    visible, many=True, context={"request": request}
                ).data
            }
        )


@extend_schema(parameters=[*LIST_PARAMS, OpenApiParameter("flow", str, enum=["INCOME", "EXPENSE"])])
class TransactionListView(HouseholdScopedMixin, generics.ListAPIView):
    """Income and expenses together, newest first (only the kinds you may see)."""

    serializer_class = TransactionSerializer
    pagination_class = StandardPagination
    queryset = Transaction.objects.none()
    required_permissions = {"GET": "dashboard.view"}

    def get_queryset(self):
        return apply_filters(self.request, visible_transactions(self.request))


# --- Dashboard -----------------------------------------------------------------


def period(request):
    """?from&to, default: this month in the household's time zone."""
    today = household_today(request.household)
    start = _date_param(request, "from") or today.replace(day=1)
    end = _date_param(request, "to") or calculations.month_end(today)
    if end < start:
        raise ValidationError({"to": ["Must be on or after the start date."]})
    if (end - start).days > 366 * 5:
        raise ValidationError({"to": ["Choose a period of at most five years."]})
    return start, end


def previous_period(start: date, end: date) -> tuple[date, date]:
    """A whole month compares with the month before; otherwise the same number of days."""
    if start.day == 1 and end == calculations.month_end(start):
        prev_start = calculations.month_start(start, 1)
        return prev_start, calculations.month_end(prev_start)
    prev_end = start - timedelta(days=1)
    return prev_end - (end - start), prev_end


PERIOD_PARAMS = [OpenApiParameter("from", date), OpenApiParameter("to", date)]
Money = serializers.DecimalField(max_digits=16, decimal_places=2)


class DashboardSummaryView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "dashboard.view"}

    @extend_schema(
        parameters=PERIOD_PARAMS,
        responses=inline_serializer(
            "DashboardSummary",
            {
                "from": serializers.DateField(),
                "to": serializers.DateField(),
                "can_see_income": serializers.BooleanField(),
                "can_see_expenses": serializers.BooleanField(),
                "income": Money,
                "expense": Money,
                "net_savings": Money,
                "regular": Money,
                "extra": Money,
                "debt_reduced": Money,
                "support_in": Money,
                "support_out": Money,
                "income_count": serializers.IntegerField(),
                "expense_count": serializers.IntegerField(),
                "previous": inline_serializer(
                    "DashboardPrevious",
                    {
                        "from": serializers.DateField(),
                        "to": serializers.DateField(),
                        "income": Money,
                        "expense": Money,
                        "net_savings": Money,
                    },
                ),
                "some_personal_hidden": serializers.BooleanField(),
            },
        ),
    )
    def get(self, request, household_id):
        start, end = period(request)
        qs = visible_transactions(request)
        current = calculations.totals(qs, start, end)
        prev_start, prev_end = previous_period(start, end)
        previous = calculations.totals(qs, prev_start, prev_end)
        flows = visible_flows(request)
        return Response(
            {
                "from": start,
                "to": end,
                "can_see_income": FlowClass.INCOME in flows,
                "can_see_expenses": FlowClass.EXPENSE in flows,
                **current,
                "previous": {
                    "from": prev_start,
                    "to": prev_end,
                    "income": previous["income"],
                    "expense": previous["expense"],
                    "net_savings": previous["net_savings"],
                },
                "some_personal_hidden": hidden_personal_exists(
                    request, txn_date__gte=start, txn_date__lte=end
                ),
            }
        )


class CategoryBreakdownView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "dashboard.view"}

    @extend_schema(
        parameters=[*PERIOD_PARAMS, OpenApiParameter("flow", str, enum=["INCOME", "EXPENSE"])],
        responses=inline_serializer(
            "CategoryBreakdownRow",
            {
                "category_id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "colour": serializers.CharField(),
                "icon": serializers.CharField(),
                "amount": Money,
                "count": serializers.IntegerField(),
            },
            many=True,
        ),
    )
    def get(self, request, household_id):
        start, end = period(request)
        flow = request.query_params.get("flow", FlowClass.EXPENSE)
        if flow not in (FlowClass.INCOME, FlowClass.EXPENSE):
            raise ValidationError({"flow": ["Use INCOME or EXPENSE."]})
        return Response(
            calculations.category_breakdown(visible_transactions(request), start, end, flow)
        )


class TrendView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "dashboard.view"}

    @extend_schema(
        parameters=[OpenApiParameter("months", int), OpenApiParameter("to", date)],
        responses=inline_serializer(
            "TrendRow",
            {"month": serializers.DateField(), "income": Money, "expense": Money},
            many=True,
        ),
    )
    def get(self, request, household_id):
        try:
            months = min(max(int(request.query_params.get("months", 6)), 1), 24)
        except ValueError:
            raise ValidationError({"months": ["Must be a number."]}) from None
        end = _date_param(request, "to") or household_today(request.household)
        return Response(calculations.trend(visible_transactions(request), end, months))
