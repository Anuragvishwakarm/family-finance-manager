"""Budgets API (design 2.8)."""

from datetime import date

from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.households.models import HouseholdSettings
from apps.ledger.calculations import month_start
from apps.ledger.serializers import household_today

from . import services
from .models import Budget
from .serializers import BudgetSerializer, CopyBudgetSerializer


def thresholds(household):
    row = HouseholdSettings.objects.filter(household=household).first()
    return sorted(row.budget_thresholds if row else [80, 100])


def recheck(request, budget):
    services.check_alerts(request.household, [budget.period_start])


Money = serializers.DecimalField(max_digits=16, decimal_places=2)
Figures = {
    "amount": Money,
    "actual": Money,
    "remaining": Money,
    "percent": serializers.IntegerField(),
    "status": serializers.ChoiceField(choices=["OK", "WARNING", "OVER"]),
}
ProgressSchema = inline_serializer(
    "BudgetProgress",
    {
        "from": serializers.DateField(),
        "to": serializers.DateField(),
        "overall": inline_serializer(
            "BudgetOverall", {**Figures, "is_sum_of_lines": serializers.BooleanField()}
        ),
        "total_expenses": Money,
        "lines": inline_serializer(
            "BudgetLineProgress",
            {"id": serializers.UUIDField(), "category": serializers.DictField(), **Figures},
            many=True,
        ),
    },
)


@extend_schema(parameters=[OpenApiParameter("period_type", str, enum=["MONTH", "YEAR"])])
class BudgetListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = BudgetSerializer
    queryset = Budget.objects.prefetch_related("lines")
    required_permissions = {"GET": "budget.view", "POST": "budget.manage"}

    def get_queryset(self):
        qs = super().get_queryset()
        kind = self.request.query_params.get("period_type")
        return qs.filter(period_type=kind) if kind in ("MONTH", "YEAR") else qs

    def perform_create(self, serializer):
        budget = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "budget.created",
            request=self.request,
            entity=budget,
            changes={"period": services.budget_label(budget)},
        )
        recheck(self.request, budget)


class BudgetDetailView(HouseholdScopedMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = BudgetSerializer
    queryset = Budget.objects.prefetch_related("lines")
    lookup_url_kwarg = "budget_id"
    http_method_names = ["get", "patch", "delete", "head", "options"]
    required_permissions = {
        "GET": "budget.view",
        "PATCH": "budget.manage",
        "DELETE": "budget.manage",
    }

    def perform_update(self, serializer):
        budget = serializer.save()
        audit.record(
            "budget.updated",
            request=self.request,
            entity=budget,
            changes={"period": services.budget_label(budget)},
        )
        recheck(self.request, budget)

    def perform_destroy(self, instance):
        audit.record(
            "budget.deleted",
            request=self.request,
            entity=instance,
            changes={"period": services.budget_label(instance)},
        )
        instance.delete()


class BudgetCopyView(HouseholdScopedMixin, APIView):
    """Copy a budget (overall amount and lines) to another period of the same kind."""

    required_permissions = {"POST": "budget.manage"}

    @extend_schema(request=CopyBudgetSerializer, responses={201: BudgetSerializer})
    def post(self, request, household_id, budget_id):
        source = generics.get_object_or_404(
            Budget.objects.filter(household=request.household), pk=budget_id
        )
        body = CopyBudgetSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = {
            "period_type": source.period_type,
            "period_start": body.validated_data["period_start"],
            "year_basis": source.year_basis,
            "overall_amount": source.overall_amount,
            "name": source.name,
            "lines": [
                {"category_id": line.category_id, "amount": line.amount}
                for line in source.lines.all()
            ],
        }
        serializer = BudgetSerializer(data=data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        budget = serializer.save(household=request.household, created_by=request.user)
        audit.record(
            "budget.copied",
            request=request,
            entity=budget,
            changes={"from": services.budget_label(source), "to": services.budget_label(budget)},
        )
        recheck(request, budget)
        return Response(
            BudgetSerializer(budget, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class BudgetProgressView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "budget.view"}

    @extend_schema(responses=ProgressSchema)
    def get(self, request, household_id, budget_id):
        budget = generics.get_object_or_404(
            Budget.objects.filter(household=request.household), pk=budget_id
        )
        return Response(services.progress(budget, thresholds(request.household)))


class CurrentBudgetView(HouseholdScopedMixin, APIView):
    """The budget covering a day (default today) with its progress, or nulls."""

    required_permissions = {"GET": "budget.view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("period_type", str, enum=["MONTH", "YEAR"]),
            OpenApiParameter("date", date),
        ],
        responses=inline_serializer(
            "CurrentBudget",
            {"budget": BudgetSerializer(allow_null=True), "progress": ProgressSchema},
        ),
    )
    def get(self, request, household_id):
        kind = request.query_params.get("period_type", "MONTH")
        raw = request.query_params.get("date")
        try:
            day = date.fromisoformat(raw) if raw else household_today(request.household)
        except ValueError:
            raise ValidationError({"date": ["Use the format YYYY-MM-DD."]}) from None
        budget = (
            services.budgets_covering(request.household.id, day).filter(period_type=kind).first()
        )
        if budget is None:
            return Response({"budget": None, "progress": None})
        return Response(
            {
                "budget": BudgetSerializer(budget, context={"request": request}).data,
                "progress": services.progress(budget, thresholds(request.household)),
            }
        )


class BudgetCompareView(HouseholdScopedMixin, APIView):
    """Budget vs actual for the last N monthly budgets (design W8)."""

    required_permissions = {"GET": "budget.view"}

    @extend_schema(
        parameters=[OpenApiParameter("months", int)],
        responses=inline_serializer(
            "BudgetCompareRow",
            {
                "period_start": serializers.DateField(),
                "label": serializers.CharField(),
                "budget": Money,
                "actual": Money,
                "percent": serializers.IntegerField(),
                "status": serializers.ChoiceField(choices=["OK", "WARNING", "OVER"]),
            },
            many=True,
        ),
    )
    def get(self, request, household_id):
        try:
            months = min(max(int(request.query_params.get("months", 6)), 1), 24)
        except ValueError:
            raise ValidationError({"months": ["Must be a number."]}) from None
        today = household_today(request.household)
        first = month_start(today, months - 1)
        budgets = Budget.objects.filter(
            household=request.household,
            period_type=Budget.PeriodType.MONTH,
            period_start__gte=first,
            period_start__lte=today,
        ).order_by("period_start")
        th = thresholds(request.household)
        rows = []
        for budget in budgets:
            data = services.progress(budget, th)["overall"]
            rows.append(
                {
                    "period_start": budget.period_start,
                    "label": services.budget_label(budget),
                    "budget": data["amount"],
                    "actual": data["actual"],
                    "percent": data["percent"],
                    "status": data["status"],
                }
            )
        return Response(rows)
