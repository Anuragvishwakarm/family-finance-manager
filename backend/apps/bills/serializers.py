from rest_framework import serializers

from apps.catalog.models import Category, Kind, PaymentMethod
from apps.ledger.calculations import month_start
from apps.ledger.models import MAX_AMOUNT
from apps.ledger.serializers import household_today

from .models import Bill, BillAccount, BillPayment
from .services import due_date_for, is_overdue


def mask(number: str) -> str:
    """Show only the last 4 characters of a consumer / account number."""
    return f"••••{number[-4:]}" if len(number) > 4 else number


def _household(serializer):
    return getattr(serializer.context.get("request"), "household", None)


class BillAccountSerializer(serializers.ModelSerializer):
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
    category = serializers.SerializerMethodField()
    consumer_number_masked = serializers.SerializerMethodField()
    start_month = serializers.DateField(required=False)

    class Meta:
        model = BillAccount
        fields = [
            "id",
            "provider_name",
            "category_id",
            "subcategory_id",
            "category",
            "consumer_number",
            "consumer_number_masked",
            "usual_amount",
            "due_day",
            "reminder_days",
            "payment_method_id",
            "start_month",
            "is_active",
            "notes",
        ]
        extra_kwargs = {"consumer_number": {"write_only": True, "required": False}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is not None:
            cats = Category.objects.filter(household=household, kind=Kind.EXPENSE)
            self.fields["category_id"].queryset = cats.filter(parent__isnull=True)
            self.fields["subcategory_id"].queryset = cats.filter(parent__isnull=False)
            self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
                household=household
            )

    def get_category(self, obj) -> dict:
        name = obj.category.name + (f" · {obj.subcategory.name}" if obj.subcategory_id else "")
        return {
            "id": obj.category_id,
            "name": name,
            "icon": obj.category.icon,
            "colour": obj.category.colour,
        }

    def get_consumer_number_masked(self, obj) -> str:
        return mask(obj.consumer_number)

    def validate_due_day(self, value):
        if not 1 <= value <= 31:
            raise serializers.ValidationError("Use a day from 1 to 31.")
        return value

    def validate_usual_amount(self, value):
        if value is not None and not 0 < value <= MAX_AMOUNT:
            raise serializers.ValidationError("Must be greater than 0.")
        return value

    def validate_provider_name(self, value):
        value = value.strip()
        clash = BillAccount.objects.filter(household=_household(self), provider_name__iexact=value)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("You already have a bill with this name.")
        return value

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        sub = attrs.get("subcategory", getattr(self.instance, "subcategory", None))
        if (
            "category" in attrs
            and "subcategory" not in attrs
            and sub
            and sub.parent_id != category.id
        ):
            attrs["subcategory"] = sub = None
        if sub is not None and sub.parent_id != category.id:
            raise serializers.ValidationError(
                {"subcategory_id": ["This subcategory belongs to a different category."]}
            )
        if "start_month" in attrs:
            attrs["start_month"] = month_start(attrs["start_month"])
        elif self.instance is None:
            attrs["start_month"] = month_start(household_today(_household(self)))
        return attrs


class BillPaymentSerializer(serializers.ModelSerializer):
    payment_method = serializers.CharField(
        source="payment_method.label", default=None, read_only=True
    )
    paid_by = serializers.CharField(source="created_by.full_name", default=None, read_only=True)

    class Meta:
        model = BillPayment
        fields = [
            "id",
            "payment_date",
            "amount",
            "payment_method",
            "reference_no",
            "is_void",
            "paid_by",
            "created_at",
        ]


class BillSerializer(serializers.ModelSerializer):
    account = serializers.SerializerMethodField()
    display_status = serializers.SerializerMethodField()
    remaining = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()

    class Meta:
        model = Bill
        fields = [
            "id",
            "account",
            "billing_month",
            "amount",
            "due_date",
            "status",
            "display_status",
            "amount_paid",
            "remaining",
            "is_estimate",
            "notes",
            "version",
            "payments",
        ]

    def get_account(self, obj) -> dict:
        a = obj.account
        return {
            "id": a.id,
            "provider_name": a.provider_name,
            "category": a.category.name,
            "icon": a.category.icon,
            "colour": a.category.colour,
            "consumer_number_masked": mask(a.consumer_number),
            "payment_method_id": a.payment_method_id,
        }

    def get_display_status(self, obj) -> str:
        """Status, or OVERDUE when unpaid after the due date (household time zone)."""
        today = self.context.get("today") or household_today(obj.account.household)
        return "OVERDUE" if is_overdue(obj, today) else obj.status

    def get_remaining(self, obj) -> str:
        return str(obj.amount - obj.amount_paid)

    def get_payments(self, obj) -> list[dict]:
        return BillPaymentSerializer(obj.payments.all(), many=True).data


class BillCreateSerializer(serializers.Serializer):
    account_id = serializers.PrimaryKeyRelatedField(
        source="account", queryset=BillAccount.objects.none()
    )
    billing_month = serializers.DateField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    due_date = serializers.DateField(required=False)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is not None:
            self.fields["account_id"].queryset = BillAccount.objects.filter(household=household)

    def validate_amount(self, value):
        if not 0 < value <= MAX_AMOUNT:
            raise serializers.ValidationError("Must be greater than 0.")
        return value

    def validate(self, attrs):
        attrs["billing_month"] = month = month_start(attrs["billing_month"])
        attrs.setdefault("due_date", due_date_for(attrs["account"], month))
        if Bill.objects.filter(account=attrs["account"], billing_month=month).exists():
            raise serializers.ValidationError(
                {"billing_month": ["This bill already has an entry for that month."]}
            )
        return attrs


class BillUpdateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    due_date = serializers.DateField(required=False)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True)
    version = serializers.IntegerField(required=False)

    def validate_amount(self, value):
        if not 0 < value <= MAX_AMOUNT:
            raise serializers.ValidationError("Must be greater than 0.")
        if self.instance is not None and value < self.instance.amount_paid:
            raise serializers.ValidationError("Cannot be less than what is already paid.")
        return value


class PaySerializer(serializers.Serializer):
    payment_date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )
    reference_no = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
    includes_late_fee = serializers.BooleanField(required=False, default=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is not None:
            self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
                household=household
            )

    def validate_amount(self, value):
        if not 0 < value <= MAX_AMOUNT:
            raise serializers.ValidationError("Must be greater than 0.")
        return value

    def validate_payment_date(self, value):
        if value > household_today(_household(self)):
            raise serializers.ValidationError("A payment cannot be in the future.")
        return value
