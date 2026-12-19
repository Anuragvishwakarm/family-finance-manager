"""Loans & EMI API (design 2.9, W5, W6)."""

from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal

from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.ledger.serializers import household_today
from apps.ledger.services import Conflict

from . import services
from .models import Loan, LoanPayment
from .serializers import (
    CloseSerializer,
    InstallmentSerializer,
    LoanCreateSerializer,
    LoanPaySerializer,
    LoanSerializer,
    PaymentSerializer,
    PrepaySerializer,
    PreviewSerializer,
    RateChangeInputSerializer,
    RateChangeSerializer,
)

LOANS = Loan.objects.select_related("borrower_person")


def plain(value):
    """Decimals, dates and schedule rows as JSON-friendly values."""
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items() if k != "payment"}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def _loan(request, loan_id):
    return generics.get_object_or_404(LOANS.filter(household=request.household), pk=loan_id)


def _detail(request, loan):
    data = LoanSerializer(LOANS.get(pk=loan.pk), context={"request": request}).data
    data["payments"] = PaymentSerializer(
        loan.payments.select_related("installment", "payment_method", "created_by"), many=True
    ).data
    data["rate_changes"] = RateChangeSerializer(loan.rate_changes.all(), many=True).data
    return data


def _refresh(request):
    services.flag_due_emis(request.household, household_today(request.household))


class LoanListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = LoanSerializer
    queryset = LOANS
    pagination_class = None
    required_permissions = {"GET": "loan.view", "POST": "loan.manage"}

    def list(self, request, *args, **kwargs):
        _refresh(request)
        return super().list(request, *args, **kwargs)

    @extend_schema(request=LoanCreateSerializer, responses={201: LoanSerializer})
    def post(self, request, *args, **kwargs):
        body = LoanCreateSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        loan = services.create_loan(request=request, data=body.validated_data)
        return Response(_detail(request, loan), status=status.HTTP_201_CREATED)


class SchedulePreviewView(HouseholdScopedMixin, APIView):
    """EMI, total interest and the full schedule before saving (W5 step 2)."""

    required_permissions = {"POST": "loan.view"}

    @extend_schema(request=PreviewSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request, household_id):
        body = PreviewSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        return Response(plain(services.preview_new_loan(body.validated_data)))


class LoanDetailView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "loan.view", "PATCH": "loan.manage"}

    @extend_schema(responses=LoanSerializer)
    def get(self, request, household_id, loan_id):
        return Response(_detail(request, _loan(request, loan_id)))

    @extend_schema(request=LoanSerializer, responses=LoanSerializer)
    def patch(self, request, household_id, loan_id):
        loan = _loan(request, loan_id)
        version = request.data.get("version")
        if version is not None and str(version) != str(loan.version):
            raise Conflict()
        body = LoanSerializer(loan, data=request.data, partial=True, context={"request": request})
        body.is_valid(raise_exception=True)
        changes = audit.diff(loan, body.validated_data)
        body.save(version=loan.version + 1)
        audit.record("loan.updated", request=request, entity=loan, changes=changes)
        return Response(_detail(request, loan))


class ScheduleView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "loan.view"}

    @extend_schema(
        parameters=[OpenApiParameter("all", bool, description="Include replaced rows")],
        responses=InstallmentSerializer(many=True),
    )
    def get(self, request, household_id, loan_id):
        loan = _loan(request, loan_id)
        rows = (
            loan.installments.order_by("installment_no", "schedule_version")
            if request.query_params.get("all") in ("1", "true")
            else services.current_rows(loan)
        )
        return Response(InstallmentSerializer(rows, many=True).data)


class PayView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "loan.pay"}

    @extend_schema(request=LoanPaySerializer, responses={201: LoanSerializer})
    def post(self, request, household_id, loan_id):
        loan = _loan(request, loan_id)
        body = LoanPaySerializer(data=request.data, loan=loan, context={"request": request})
        body.is_valid(raise_exception=True)
        services.pay_emi(request=request, loan=loan, data=body.validated_data)
        return Response(_detail(request, loan), status=status.HTTP_201_CREATED)


class PaymentVoidView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "loan.pay"}

    @extend_schema(request=None, responses=LoanSerializer)
    def post(self, request, household_id, loan_id, payment_id):
        loan = _loan(request, loan_id)
        payment = generics.get_object_or_404(LoanPayment.objects.filter(loan=loan), pk=payment_id)
        services.void_payment(request=request, loan=loan, payment=payment)
        return Response(_detail(request, loan))


class _PreviewOrCommit(HouseholdScopedMixin, APIView):
    """POST with "preview": true returns what would change; without it, does it."""

    required_permissions = {"POST": "loan.manage"}
    serializer = None
    operation = None

    def post(self, request, household_id, loan_id):
        loan = _loan(request, loan_id)
        kwargs = {"loan": loan} if self.serializer is not RateChangeInputSerializer else {}
        body = self.serializer(data=request.data, context={"request": request}, **kwargs)
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        commit = not data.pop("preview", False)
        result = type(self).operation(request=request, loan=loan, data=data, commit=commit)
        if not commit:
            return Response({"preview": plain(result)})
        return Response(
            {"preview": plain(result), "loan": _detail(request, loan)},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(request=PrepaySerializer, responses=OpenApiTypes.OBJECT)
class PrepayView(_PreviewOrCommit):
    serializer = PrepaySerializer
    operation = staticmethod(services.prepay)


@extend_schema(request=RateChangeInputSerializer, responses=OpenApiTypes.OBJECT)
class RateChangeView(_PreviewOrCommit):
    serializer = RateChangeInputSerializer
    operation = staticmethod(services.change_rate)


@extend_schema(request=CloseSerializer, responses=OpenApiTypes.OBJECT)
class CloseView(_PreviewOrCommit):
    serializer = CloseSerializer
    operation = staticmethod(services.close)


class LoanSummaryView(HouseholdScopedMixin, APIView):
    """Dashboard EMI summary: outstanding, this month's EMIs, interest this FY, next EMI."""

    required_permissions = {"GET": "loan.view"}

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        _refresh(request)
        return Response(
            plain(services.summary(request.household, household_today(request.household)))
        )
