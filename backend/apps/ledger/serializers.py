from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from apps.catalog.models import Category, Kind, Nature, PaymentMethod
from apps.core import modules
from apps.households.models import FamilyPerson
from apps.moneyaccounts.models import MoneyAccount

from .access import can_edit
from .models import MAX_AMOUNT, FlowClass, Transaction


def household_today(household):
    return timezone.now().astimezone(ZoneInfo(household.timezone)).date()


class TransactionSerializer(serializers.ModelSerializer):
    """What the app shows for one ledger row."""

    category = serializers.SerializerMethodField()
    subcategory = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    account = serializers.SerializerMethodField()
    paid_by_person = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.full_name", default=None)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id",
            "txn_date",
            "flow_class",
            "direction",
            "amount",
            "category",
            "subcategory",
            "payment_method",
            "account",
            "paid_by_person",
            "description",
            "nature",
            "scope",
            "entry_mode",
            "source_type",
            "reference_no",
            "is_void",
            "voided_at",
            "void_reason",
            "version",
            "created_by_name",
            "created_at",
            "can_edit",
        ]

    def _ref(self, obj, extra=()):
        if obj is None:
            return None
        data = {"id": obj.id, "name": str(obj)}
        for field in extra:
            data[field] = getattr(obj, field)
        return data

    def get_category(self, obj) -> dict | None:
        return self._ref(obj.category, ("colour", "icon"))

    def get_subcategory(self, obj) -> dict | None:
        return self._ref(obj.subcategory)

    def get_payment_method(self, obj) -> dict | None:
        return self._ref(obj.payment_method, ("type",))

    def get_account(self, obj) -> dict | None:
        return self._ref(obj.account, ("kind",))

    def get_paid_by_person(self, obj) -> dict | None:
        return self._ref(obj.paid_by_person)

    def get_can_edit(self, obj) -> bool:
        request = self.context.get("request")
        return bool(
            request and not obj.is_void and obj.source_type == "MANUAL" and can_edit(request, obj)
        )


class TransactionWriteSerializer(serializers.Serializer):
    """Fields a person types in. The view fixes the flow class (income / expense)."""

    txn_date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", queryset=Category.objects.none()
    )
    subcategory_id = serializers.PrimaryKeyRelatedField(
        source="subcategory", queryset=Category.objects.none(), allow_null=True, required=False
    )
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )
    paid_by_person_id = serializers.PrimaryKeyRelatedField(
        source="paid_by_person",
        queryset=FamilyPerson.objects.none(),
        allow_null=True,
        required=False,
    )
    account_id = serializers.PrimaryKeyRelatedField(
        source="account",
        queryset=MoneyAccount.objects.none(),
        allow_null=True,
        required=False,
    )
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    nature = serializers.ChoiceField(choices=Nature.choices, required=False, allow_blank=True)
    scope = serializers.ChoiceField(choices=Transaction.Scope.choices, required=False)
    entry_mode = serializers.ChoiceField(
        choices=[("QUICK", "Quick"), ("DETAILED", "Detailed")], required=False
    )
    reference_no = serializers.CharField(max_length=64, required=False, allow_blank=True)
    version = serializers.IntegerField(required=False, write_only=True)

    def __init__(self, *args, flow_class: str = FlowClass.EXPENSE, **kwargs):
        super().__init__(*args, **kwargs)
        self.flow_class = flow_class
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if household is None:  # e.g. building the API schema
            return
        kind = Kind.INCOME if flow_class == FlowClass.INCOME else Kind.EXPENSE
        cats = Category.objects.filter(household=household, kind=kind)
        self.fields["category_id"].queryset = cats.filter(parent__isnull=True)
        self.fields["subcategory_id"].queryset = cats.filter(parent__isnull=False)
        self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
            household=household
        )
        self.fields["paid_by_person_id"].queryset = FamilyPerson.objects.filter(household=household)
        self.fields["account_id"].queryset = MoneyAccount.objects.filter(household=household)
        if flow_class == FlowClass.INCOME:
            # Income is always a family entry; Regular / Extra is for spending.
            for name in ("nature", "scope"):
                self.fields.pop(name)

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        if value > MAX_AMOUNT:
            raise serializers.ValidationError("Must be at most ₹10,00,00,000.")
        return value

    def validate_txn_date(self, value):
        today = household_today(self.context["request"].household)
        if value > today + timedelta(days=366):
            raise serializers.ValidationError("Date can be at most one year ahead.")
        return value

    def _unchanged(self, field, obj):
        return self.instance is not None and getattr(self.instance, f"{field}_id") == obj.id

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        if (
            "category" in attrs
            and category.is_archived
            and not self._unchanged("category", category)
        ):
            raise serializers.ValidationError({"category_id": ["This category is archived."]})
        sub = attrs.get("subcategory", getattr(self.instance, "subcategory", None))
        if (
            "category" in attrs
            and "subcategory" not in attrs
            and sub
            and sub.parent_id != category.id
        ):
            attrs["subcategory"] = sub = None  # category changed: old subcategory no longer fits
        if sub is not None:
            if sub.parent_id != category.id:
                raise serializers.ValidationError(
                    {"subcategory_id": ["This subcategory belongs to a different category."]}
                )
            if sub.is_archived and not self._unchanged("subcategory", sub):
                raise serializers.ValidationError(
                    {"subcategory_id": ["This subcategory is archived."]}
                )
        method = attrs.get("payment_method")
        if (
            method is not None
            and not method.is_active
            and not self._unchanged("payment_method", method)
        ):
            raise serializers.ValidationError(
                {"payment_method_id": ["This payment method is turned off."]}
            )
        if not modules.enabled("accounts"):
            # Accounts switched off: leave any stored link exactly as it is.
            attrs.pop("account", None)
        account = attrs.get("account")
        if account is not None and account.is_archived and not self._unchanged("account", account):
            raise serializers.ValidationError({"account_id": ["This account is archived."]})
        if (
            self.flow_class == FlowClass.EXPENSE
            and self.instance is None
            and not attrs.get("nature")
        ):
            attrs["nature"] = category.default_nature  # e.g. Milk = Regular, Sweets = Extra
        return attrs


class VoidSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class DuplicateCheckSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    category_id = serializers.UUIDField()
    txn_date = serializers.DateField()
    reference_no = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
