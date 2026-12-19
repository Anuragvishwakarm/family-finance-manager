"""Bills API (design 2.7)."""

from datetime import date

from django.db.models import Prefetch, Sum
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.ledger.calculations import month_end, month_start
from apps.ledger.serializers import household_today
from apps.ledger.services import Conflict

from . import services
from .models import Bill, BillAccount, BillPayment
from .serializers import (
    BillAccountSerializer,
    BillCreateSerializer,
    BillSerializer,
    BillUpdateSerializer,
    PaySerializer,
)

BILLS = Bill.objects.select_related(
    "account", "account__category", "account__household"
).prefetch_related(
    Prefetch(
        "payments", queryset=BillPayment.objects.select_related("payment_method", "created_by")
    )
)


def _month(request):
    raw = request.query_params.get("month")
    today = household_today(request.household)
    if not raw:
        return month_start(today), today
    try:
        return month_start(date.fromisoformat(raw)), today
    except ValueError:
        raise ValidationError({"month": ["Use the format YYYY-MM-DD."]}) from None


def _refresh(request, today):
    services.ensure_bills(request.household, today, request.user.pk)
    services.flag_overdue(request.household, today)


class BillAccountListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = BillAccountSerializer
    queryset = BillAccount.objects.select_related("category", "subcategory")
    pagination_class = None
    required_permissions = {"GET": "bill.view", "POST": "bill.manage"}

    def perform_create(self, serializer):
        account = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "bill_account.created",
            request=self.request,
            entity=account,
            changes={"provider": account.provider_name, "due_day": account.due_day},
        )
        services.ensure_bills(
            self.request.household, household_today(self.request.household), self.request.user.pk
        )


class BillAccountDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = BillAccountSerializer
    queryset = BillAccount.objects.select_related("category", "subcategory")
    lookup_url_kwarg = "account_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "bill.view", "PATCH": "bill.manage"}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        changes.pop("consumer_number", None)  # never copy account numbers into the log
        serializer.save()
        if changes:
            audit.record(
                "bill_account.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )


@extend_schema(
    parameters=[
        OpenApiParameter("month", date, description="Any day in the month; default this month"),
        OpenApiParameter("status", str, enum=["due", "overdue", "paid", "all"]),
    ]
)
class BillListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    """Bills due in a month. Opening the list also creates the month's bills."""

    serializer_class = BillSerializer
    queryset = BILLS
    pagination_class = None
    required_permissions = {"GET": "bill.view", "POST": "bill.manage"}

    def get_serializer_context(self):
        return {
            **super().get_serializer_context(),
            "today": household_today(self.request.household),
        }

    def get_queryset(self):
        month, today = _month(self.request)
        qs = super().get_queryset()
        wanted = self.request.query_params.get("status", "all")
        open_ = [Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID]
        if wanted == "overdue":
            # Overdue bills from any earlier month too: they still need paying.
            return qs.filter(status__in=open_, due_date__lt=today)
        qs = qs.filter(due_date__gte=month, due_date__lte=month_end(month))
        if wanted == "due":
            return qs.filter(status__in=open_)
        if wanted == "paid":
            return qs.filter(status=Bill.Status.PAID)
        return qs

    def list(self, request, *args, **kwargs):
        _refresh(request, household_today(request.household))
        return super().list(request, *args, **kwargs)

    @extend_schema(request=BillCreateSerializer, responses={201: BillSerializer})
    def post(self, request, *args, **kwargs):
        body = BillCreateSerializer(data=request.data, context=self.get_serializer_context())
        body.is_valid(raise_exception=True)
        bill = Bill.objects.create(
            household=request.household, created_by=request.user, **body.validated_data
        )
        audit.record(
            "bill.created",
            request=request,
            entity=bill,
            changes={"provider": bill.account.provider_name, "amount": str(bill.amount)},
        )
        return Response(
            BillSerializer(BILLS.get(pk=bill.pk), context=self.get_serializer_context()).data,
            status=201,
        )


class BillDetailView(HouseholdScopedMixin, generics.RetrieveAPIView):
    serializer_class = BillSerializer
    queryset = BILLS
    lookup_url_kwarg = "bill_id"
    required_permissions = {"GET": "bill.view", "PATCH": "bill.manage"}

    @extend_schema(request=BillUpdateSerializer, responses=BillSerializer)
    def patch(self, request, household_id, bill_id):
        bill = self.get_object()
        if bill.status == Bill.Status.CANCELLED:
            raise services.BusinessRuleError("This bill was cancelled.", "bill_closed")
        body = BillUpdateSerializer(bill, data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        version = data.pop("version", None)
        if version is not None and version != bill.version:
            raise Conflict()
        changes = audit.diff(bill, data)
        for key, value in data.items():
            setattr(bill, key, value)
        if "amount" in data:
            bill.is_estimate = False
        services.recalculate(bill)
        if changes:
            audit.record("bill.updated", request=request, entity=bill, changes=changes)
        return Response(BillSerializer(BILLS.get(pk=bill.pk), context={"request": request}).data)


class BillPayView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "bill.pay"}

    @extend_schema(request=PaySerializer, responses={201: BillSerializer})
    def post(self, request, household_id, bill_id):
        bill = generics.get_object_or_404(
            Bill.objects.filter(household=request.household), pk=bill_id
        )
        body = PaySerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        services.pay(request=request, bill=bill, data=body.validated_data)
        return Response(
            BillSerializer(BILLS.get(pk=bill.pk), context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class BillPaymentVoidView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "bill.pay"}

    @extend_schema(request=None, responses=BillSerializer)
    def post(self, request, household_id, bill_id, payment_id):
        payment = generics.get_object_or_404(
            BillPayment.objects.filter(household=request.household, bill_id=bill_id).select_related(
                "transaction"
            ),
            pk=payment_id,
        )
        services.void_payment(request=request, payment=payment)
        return Response(BillSerializer(BILLS.get(pk=bill_id), context={"request": request}).data)


class BillCancelView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "bill.manage"}

    @extend_schema(request=None, responses=BillSerializer)
    def post(self, request, household_id, bill_id):
        bill = generics.get_object_or_404(BILLS.filter(household=request.household), pk=bill_id)
        services.cancel(request=request, bill=bill)
        return Response(BillSerializer(BILLS.get(pk=bill_id), context={"request": request}).data)


class BillSummaryView(HouseholdScopedMixin, APIView):
    """For the dashboard: this month's bills at a glance."""

    required_permissions = {"GET": "bill.view"}

    @extend_schema(
        parameters=[OpenApiParameter("month", date)],
        responses=inline_serializer(
            "BillSummary",
            {
                "month": serializers.DateField(),
                "total": serializers.DecimalField(max_digits=16, decimal_places=2),
                "paid": serializers.DecimalField(max_digits=16, decimal_places=2),
                "count": serializers.IntegerField(),
                "paid_count": serializers.IntegerField(),
                "due_count": serializers.IntegerField(),
                "overdue_count": serializers.IntegerField(),
                "next_due": BillSerializer(allow_null=True),
            },
        ),
    )
    def get(self, request, household_id):
        month, today = _month(request)
        _refresh(request, today)
        bills = BILLS.filter(household=request.household).exclude(status=Bill.Status.CANCELLED)
        in_month = bills.filter(due_date__gte=month, due_date__lte=month_end(month))
        open_ = [Bill.Status.UNPAID, Bill.Status.PARTIALLY_PAID]
        totals = in_month.aggregate(total=Sum("amount"), paid=Sum("amount_paid"))
        next_due = bills.filter(status__in=open_, due_date__gte=today).order_by("due_date").first()
        ctx = {"request": request, "today": today}
        return Response(
            {
                "month": month,
                "total": totals["total"] or 0,
                "paid": totals["paid"] or 0,
                "count": in_month.count(),
                "paid_count": in_month.filter(status=Bill.Status.PAID).count(),
                "due_count": in_month.filter(status__in=open_).count(),
                "overdue_count": bills.filter(status__in=open_, due_date__lt=today).count(),
                "next_due": BillSerializer(next_due, context=ctx).data if next_due else None,
            }
        )
