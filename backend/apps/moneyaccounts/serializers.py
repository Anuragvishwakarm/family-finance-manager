from rest_framework import serializers

from apps.households.models import FamilyPerson
from apps.ledger.models import MAX_AMOUNT

from .models import AccountTransfer, MoneyAccount


class MoneyAccountSerializer(serializers.ModelSerializer):
    holder_id = serializers.PrimaryKeyRelatedField(
        source="holder", queryset=FamilyPerson.objects.none(), allow_null=True, required=False
    )
    holder_name = serializers.CharField(source="holder.name", read_only=True, default=None)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    masked_number = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()
    due = serializers.SerializerMethodField()
    available_credit = serializers.SerializerMethodField()

    class Meta:
        model = MoneyAccount
        fields = [
            "id",
            "name",
            "kind",
            "kind_label",
            "institution",
            "last4",
            "masked_number",
            "holder_id",
            "holder_name",
            "opening_balance",
            "opening_date",
            "credit_limit",
            "include_in_total",
            "is_archived",
            "notes",
            "version",
            "balance",
            "due",
            "available_credit",
            "created_at",
        ]
        read_only_fields = ["id", "version", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if household is not None:
            self.fields["holder_id"].queryset = FamilyPerson.objects.filter(household=household)

    def _figures(self, obj) -> dict:
        return self.context.get("figures", {}).get(obj.id, {})

    def get_masked_number(self, obj) -> str:
        return f"•••• {obj.last4}" if obj.last4 else ""

    def get_balance(self, obj) -> str | None:
        v = self._figures(obj).get("balance")
        return None if v is None else str(v)

    def get_due(self, obj) -> str | None:
        v = self._figures(obj).get("due")
        return None if v is None else str(v)

    def get_available_credit(self, obj) -> str | None:
        v = self._figures(obj).get("available_credit")
        return None if v is None else str(v)

    def validate_name(self, value):
        value = value.strip()
        household = self.context["request"].household
        qs = MoneyAccount.objects.filter(household=household, name__iexact=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("You already have an account with this name.")
        return value

    def validate_last4(self, value):
        value = (value or "").strip()
        if value and (len(value) != 4 or not value.isdigit()):
            raise serializers.ValidationError("Only the last 4 digits, please.")
        return value

    def validate_opening_balance(self, value):
        if abs(value) > MAX_AMOUNT:
            raise serializers.ValidationError("Must be at most ₹10,00,00,000.")
        return value

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        if kind != MoneyAccount.Kind.CREDIT_CARD:
            attrs["credit_limit"] = None
        elif attrs.get("credit_limit") is not None and attrs["credit_limit"] <= 0:
            raise serializers.ValidationError({"credit_limit": ["Must be greater than 0."]})
        return attrs


class TransferSerializer(serializers.ModelSerializer):
    from_account_id = serializers.PrimaryKeyRelatedField(
        source="from_account", queryset=MoneyAccount.objects.none()
    )
    to_account_id = serializers.PrimaryKeyRelatedField(
        source="to_account", queryset=MoneyAccount.objects.none()
    )
    from_account_name = serializers.CharField(source="from_account.name", read_only=True)
    to_account_name = serializers.CharField(source="to_account.name", read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, default=None
    )

    class Meta:
        model = AccountTransfer
        fields = [
            "id",
            "from_account_id",
            "from_account_name",
            "to_account_id",
            "to_account_name",
            "amount",
            "transfer_date",
            "note",
            "reference_no",
            "is_void",
            "voided_at",
            "created_by_name",
            "created_at",
        ]
        read_only_fields = ["id", "is_void", "voided_at", "created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if household is not None:
            qs = MoneyAccount.objects.filter(household=household)
            self.fields["from_account_id"].queryset = qs
            self.fields["to_account_id"].queryset = qs

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        if value > MAX_AMOUNT:
            raise serializers.ValidationError("Must be at most ₹10,00,00,000.")
        return value
