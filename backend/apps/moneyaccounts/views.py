"""Money accounts API: balances, statements and transfers between accounts."""

from datetime import date, timedelta

from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.households.access import HouseholdScopedMixin
from apps.households.errors import BusinessRuleError
from apps.ledger.serializers import household_today
from apps.ledger.services import Conflict

from . import services
from .models import AccountTransfer, MoneyAccount
from .serializers import MoneyAccountSerializer, TransferSerializer

VIEW, MANAGE = "account.view", "account.manage"


def _date(request, key, default):
    raw = request.query_params.get(key)
    if not raw:
        return default
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({key: ["Use the format YYYY-MM-DD."]}) from None


def _account(request, account_id) -> MoneyAccount:
    return generics.get_object_or_404(
        MoneyAccount.objects.select_related("holder").filter(household=request.household),
        pk=account_id,
    )


def _figures(request, accounts) -> dict:
    accounts = list(accounts)
    today = household_today(request.household)
    bal = services.balances(request.household, accounts, today)
    return {a.id: services.display(a, bal[a.id]) for a in accounts}


def _one(request, account) -> dict:
    ctx = {"request": request, "figures": _figures(request, [account])}
    return MoneyAccountSerializer(account, context=ctx).data


@extend_schema(parameters=[OpenApiParameter("include_archived", bool)])
class AccountListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = MoneyAccountSerializer
    queryset = MoneyAccount.objects.select_related("holder")
    pagination_class = None
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("include_archived") not in ("1", "true"):
            qs = qs.filter(is_archived=False)
        return qs

    def list(self, request, *args, **kwargs):
        accounts = list(self.get_queryset())
        ctx = {"request": request, "figures": _figures(request, accounts)}
        return Response(MoneyAccountSerializer(accounts, many=True, context=ctx).data)

    def create(self, request, *args, **kwargs):
        from apps.subscriptions import entitlements

        body = MoneyAccountSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        entitlements.check(request.household, "accounts.max")
        account = body.save(household=request.household, created_by=request.user)
        audit.record(
            "account.created",
            request=request,
            entity=account,
            entity_type="money_account",
            changes={"name": account.name, "kind": account.kind},
        )
        return Response(_one(request, account), status=status.HTTP_201_CREATED)


class AccountDetailView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW, "PATCH": MANAGE, "DELETE": MANAGE}

    @extend_schema(responses=MoneyAccountSerializer)
    def get(self, request, household_id, account_id):
        return Response(_one(request, _account(request, account_id)))

    @extend_schema(request=MoneyAccountSerializer, responses=MoneyAccountSerializer)
    def patch(self, request, household_id, account_id):
        account = _account(request, account_id)
        version = request.data.get("version")
        if version is not None and str(version) != str(account.version):
            raise Conflict()
        body = MoneyAccountSerializer(
            account, data=request.data, partial=True, context={"request": request}
        )
        body.is_valid(raise_exception=True)
        data = body.validated_data
        if data.get("is_archived") is False and account.is_archived:
            from apps.subscriptions import entitlements

            entitlements.check(request.household, "accounts.max")
        changes = audit.diff(account, data)
        body.save(version=account.version + 1)
        if changes:
            action = "account.archived" if data.get("is_archived") else "account.updated"
            audit.record(
                action,
                request=request,
                entity=account,
                entity_type="money_account",
                changes=changes,
            )
        return Response(_one(request, account))

    def delete(self, request, household_id, account_id):
        account = _account(request, account_id)
        if services.has_activity(account):
            raise BusinessRuleError(
                "This account has entries or transfers. Archive it instead, so history stays.",
                "account_in_use",
            )
        audit.record(
            "account.deleted",
            request=request,
            entity=account,
            entity_type="money_account",
            changes={"name": account.name},
        )
        account.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountSummaryView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW}

    @extend_schema(operation_id="accounts_summary", responses=OpenApiTypes.OBJECT)
    def get(self, request, household_id):
        today = household_today(request.household)
        data = services.summary(request.household, today)
        for row in data["by_kind"]:
            row["balance"] = str(row["balance"])
        return Response({k: (str(v) if hasattr(v, "quantize") else v) for k, v in data.items()})


class AccountStatementView(HouseholdScopedMixin, APIView):
    required_permissions = {"GET": VIEW}

    @extend_schema(
        operation_id="account_statement",
        parameters=[OpenApiParameter("from", date), OpenApiParameter("to", date)],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request, household_id, account_id):
        account = _account(request, account_id)
        today = household_today(request.household)
        end = _date(request, "to", today)
        start = _date(request, "from", end - timedelta(days=89))
        if start > end:
            raise ValidationError({"from": ["Must be on or before the end date."]})
        if (end - start).days > 400:
            raise ValidationError({"from": ["Choose at most about 13 months at a time."]})
        data = services.statement(account, start, end)
        for item in data["items"]:
            item["amount"] = str(item["amount"])
            item["balance_after"] = str(item["balance_after"])
        for key in ("opening", "money_in", "money_out", "closing"):
            data[key] = str(data[key])
        data["account"] = _one(request, account)
        return Response(data)


@extend_schema(parameters=[OpenApiParameter("account", str)])
class TransferListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = TransferSerializer
    queryset = AccountTransfer.objects.select_related("from_account", "to_account", "created_by")
    required_permissions = {"GET": VIEW, "POST": MANAGE}

    def get_queryset(self):
        qs = super().get_queryset().filter(is_void=False)
        acc = self.request.query_params.get("account")
        if acc:
            from django.db.models import Q

            qs = qs.filter(Q(from_account_id=acc) | Q(to_account_id=acc))
        return qs

    def create(self, request, *args, **kwargs):
        body = TransferSerializer(data=request.data, context={"request": request})
        body.is_valid(raise_exception=True)
        t = services.create_transfer(request=request, data=dict(body.validated_data))
        return Response(TransferSerializer(t).data, status=status.HTTP_201_CREATED)


class TransferVoidView(HouseholdScopedMixin, APIView):
    required_permissions = {"POST": MANAGE}

    @extend_schema(request=None, responses=TransferSerializer)
    def post(self, request, household_id, transfer_id):
        t = generics.get_object_or_404(
            AccountTransfer.objects.filter(household=request.household), pk=transfer_id
        )
        services.void_transfer(request=request, transfer=t)
        return Response(TransferSerializer(t).data)
