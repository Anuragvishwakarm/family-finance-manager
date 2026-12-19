"""Family support API (design 2.11, W10–W12)."""

from datetime import date

from django.db.models import Prefetch, Q
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.ledger.calculations import month_end, month_start
from apps.ledger.serializers import household_today
from apps.ledger.services import Conflict

from . import services
from .models import Contributor, Receipt, Transfer
from .serializers import (
    CancelSerializer,
    ContributorSerializer,
    MarkSentSerializer,
    ReceiptInputSerializer,
    TransferSerializer,
    TransferUpdateSerializer,
    TransferWriteSerializer,
)

TRANSFERS = Transfer.objects.select_related("sender", "receiver", "created_by").prefetch_related(
    Prefetch("receipts", queryset=Receipt.objects.select_related("received_by", "created_by"))
)


def _transfer(request, transfer_id):
    return generics.get_object_or_404(TRANSFERS.filter(household=request.household), pk=transfer_id)


def _out(request, transfer):
    return TransferSerializer(TRANSFERS.get(pk=transfer.pk)).data


def _date(request, key):
    raw = request.query_params.get(key)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({key: ["Use the format YYYY-MM-DD."]}) from None


class ContributorListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = ContributorSerializer
    queryset = Contributor.objects.select_related("family_person")
    pagination_class = None
    required_permissions = {"GET": "support.view", "POST": "support.add"}

    def perform_create(self, serializer):
        c = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "contributor.created",
            request=self.request,
            entity=c,
            changes={"name": c.name, "relationship": c.relationship, "city": c.city},
        )


class ContributorDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = ContributorSerializer
    queryset = Contributor.objects.select_related("family_person")
    lookup_url_kwarg = "contributor_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "support.view", "PATCH": "support.manage"}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "contributor.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )


@extend_schema(
    parameters=[
        OpenApiParameter("direction", str, enum=["INBOUND", "OUTBOUND", "INTERNAL"]),
        OpenApiParameter("status", str, enum=["open", "pending", *Transfer.Status.values]),
        OpenApiParameter("person", str, description="Contributor id (sender or receiver)"),
        OpenApiParameter("month", date, description="Month the money was for"),
        OpenApiParameter("from", date),
        OpenApiParameter("to", date),
    ]
)
class TransferListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = TransferSerializer
    queryset = TRANSFERS
    pagination_class = None
    required_permissions = {"GET": "support.view", "POST": "support.add"}

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("direction"):
            qs = qs.filter(direction=p["direction"])
        wanted = p.get("status")
        if wanted == "open":  # money still expected, or still to send
            qs = qs.filter(
                Q(direction="INBOUND", status__in=["SENT", "PARTIALLY_RECEIVED"])
                | Q(status="PENDING")
            )
        elif wanted == "pending":
            qs = qs.filter(direction="INBOUND", status__in=["SENT", "PARTIALLY_RECEIVED"])
        elif wanted:
            qs = qs.filter(status=wanted)
        if p.get("person"):
            qs = qs.filter(Q(sender_id=p["person"]) | Q(receiver_id=p["person"]))
        month = _date(self.request, "month")
        if month:
            qs = qs.filter(applicable_month=month_start(month))
        start, end = _date(self.request, "from"), _date(self.request, "to")
        if start:
            qs = qs.filter(transfer_date__gte=start)
        if end:
            qs = qs.filter(transfer_date__lte=end)
        return qs[:300]

    @extend_schema(request=TransferWriteSerializer, responses={201: TransferSerializer})
    def post(self, request, *args, **kwargs):
        body = TransferWriteSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        transfer = services.create_transfer(request=request, data=dict(body.validated_data))
        return Response(_out(request, transfer), status=status.HTTP_201_CREATED)


class TransferDetailView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "support.view", "PATCH": "support.manage"}

    @extend_schema(responses=TransferSerializer)
    def get(self, request, household_id, transfer_id):
        return Response(_out(request, _transfer(request, transfer_id)))

    @extend_schema(request=TransferUpdateSerializer, responses=TransferSerializer)
    def patch(self, request, household_id, transfer_id):
        transfer = _transfer(request, transfer_id)
        version = request.data.get("version")
        if version is not None and int(version) != transfer.version:
            raise Conflict()
        body = TransferUpdateSerializer(
            transfer, data=request.data, partial=True, context={"request": request}
        )
        body.is_valid(raise_exception=True)
        services.update(request=request, transfer=transfer, data=dict(body.validated_data))
        return Response(_out(request, transfer))


class ReceiptCreateView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "support.confirm"}

    @extend_schema(request=ReceiptInputSerializer, responses={201: TransferSerializer})
    def post(self, request, household_id, transfer_id):
        transfer = _transfer(request, transfer_id)
        body = ReceiptInputSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        data = dict(body.validated_data)
        data.setdefault("amount", transfer.amount - transfer.amount_received)
        services.add_receipt(request=request, transfer=transfer, data=data)
        return Response(_out(request, transfer), status=status.HTTP_201_CREATED)


class ReceiptVoidView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "support.confirm"}

    @extend_schema(request=None, responses=TransferSerializer)
    def post(self, request, household_id, transfer_id, receipt_id):
        transfer = _transfer(request, transfer_id)
        receipt = generics.get_object_or_404(
            Receipt.objects.select_related("transaction").filter(transfer=transfer),
            pk=receipt_id,
        )
        services.void_receipt(request=request, transfer=transfer, receipt=receipt)
        return Response(_out(request, transfer))


class MarkSentView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "support.add"}

    @extend_schema(request=MarkSentSerializer, responses=TransferSerializer)
    def post(self, request, household_id, transfer_id):
        transfer = _transfer(request, transfer_id)
        body = MarkSentSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        sent_on = body.validated_data.get("sent_on")
        if sent_on and sent_on > household_today(request.household):
            raise ValidationError({"sent_on": ["Cannot be in the future."]})
        services.mark_sent(request=request, transfer=transfer, sent_on=sent_on)
        return Response(_out(request, transfer))


class CancelView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": "support.manage"}

    @extend_schema(request=CancelSerializer, responses=TransferSerializer)
    def post(self, request, household_id, transfer_id):
        transfer = _transfer(request, transfer_id)
        body = CancelSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        services.cancel(
            request=request, transfer=transfer, reason=body.validated_data.get("reason", "")
        )
        return Response(_out(request, transfer))


class SupportSummaryView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": "support.view"}

    @extend_schema(
        parameters=[OpenApiParameter("from", date), OpenApiParameter("to", date)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, household_id):
        today = household_today(request.household)
        start = _date(request, "from") or month_start(today)
        end = _date(request, "to") or month_end(today)
        if end < start:
            raise ValidationError({"to": ["Must be after the start date."]})
        return Response(services.summary(request.household, start, end))
