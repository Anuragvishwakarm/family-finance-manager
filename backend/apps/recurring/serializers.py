from rest_framework import serializers

from apps.catalog.models import Category, Nature, PaymentMethod
from apps.households.models import FamilyPerson
from apps.ledger.models import MAX_AMOUNT

from .models import RecurringRule, UpcomingItem
from .schedule import describe


def _ref(obj, label="name"):
    return {"id": str(obj.pk), "name": getattr(obj, label)} if obj else None


def schedule_text(rule: RecurringRule) -> str:
    return describe(
        rule.frequency,
        rule.interval,
        rule.start_date,
        rule.by_weekday,
        rule.by_month_day,
        rule.by_month,
    )


class RuleSerializer(serializers.ModelSerializer):
    category = serializers.SerializerMethodField()
    subcategory = serializers.SerializerMethodField()
    payment_method = serializers.SerializerMethodField()
    paid_by_person = serializers.SerializerMethodField()
    schedule_text = serializers.SerializerMethodField()
    next_due = serializers.SerializerMethodField()

    class Meta:
        model = RecurringRule
        fields = [
            "id",
            "target_type",
            "description",
            "amount",
            "amount_varies",
            "category",
            "subcategory",
            "payment_method",
            "paid_by_person",
            "nature",
            "frequency",
            "interval",
            "by_weekday",
            "by_month_day",
            "by_month",
            "start_date",
            "end_date",
            "status",
            "remind_days_before",
            "schedule_text",
            "next_due",
            "version",
        ]

    def get_category(self, obj) -> dict | None:
        return _ref(obj.category)

    def get_subcategory(self, obj) -> dict | None:
        return _ref(obj.subcategory)

    def get_payment_method(self, obj) -> dict | None:
        return _ref(obj.payment_method, "label")

    def get_paid_by_person(self, obj) -> dict | None:
        return _ref(obj.paid_by_person)

    def get_schedule_text(self, obj) -> str:
        return schedule_text(obj)

    def get_next_due(self, obj) -> str | None:
        nxt = getattr(obj, "next_due", None)
        return nxt.isoformat() if nxt else None


class RuleWriteSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(choices=RecurringRule.Target.choices)
    description = serializers.CharField(max_length=200)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    amount_varies = serializers.BooleanField(required=False, default=False)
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
    nature = serializers.ChoiceField(choices=Nature.choices, required=False, allow_blank=True)
    frequency = serializers.ChoiceField(choices=RecurringRule.Frequency.choices)
    interval = serializers.IntegerField(min_value=1, max_value=36, required=False, default=1)
    by_weekday = serializers.IntegerField(min_value=0, max_value=6, allow_null=True, required=False)
    by_month_day = serializers.IntegerField(
        min_value=1, max_value=31, allow_null=True, required=False
    )
    by_month = serializers.IntegerField(min_value=1, max_value=12, allow_null=True, required=False)
    start_date = serializers.DateField()
    end_date = serializers.DateField(allow_null=True, required=False)
    remind_days_before = serializers.IntegerField(
        min_value=0, max_value=30, allow_null=True, required=False
    )
    version = serializers.IntegerField(required=False, write_only=True)

    def __init__(self, *args, target: str | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if self.instance is not None:
            self.fields.pop("target_type")
            target = self.instance.target_type
        if household is None:
            return
        target = target or RecurringRule.Target.EXPENSE
        cats = Category.objects.filter(household=household, kind=target)
        self.fields["category_id"].queryset = cats.filter(parent__isnull=True)
        self.fields["subcategory_id"].queryset = cats.filter(parent__isnull=False)
        self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
            household=household
        )
        self.fields["paid_by_person_id"].queryset = FamilyPerson.objects.filter(household=household)

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        if value > MAX_AMOUNT:
            raise serializers.ValidationError("Must be at most ₹10,00,00,000.")
        return value

    def validate(self, attrs):
        inst = self.instance
        get = lambda k: attrs.get(k, getattr(inst, k, None))  # noqa: E731
        category, sub = get("category"), get("subcategory")
        if "category" in attrs and category.is_archived:
            raise serializers.ValidationError({"category_id": ["This category is archived."]})
        if sub is not None and sub.parent_id != category.id:
            if "subcategory" in attrs:
                raise serializers.ValidationError(
                    {"subcategory_id": ["This subcategory belongs to a different category."]}
                )
            attrs["subcategory"] = None
        start, end = get("start_date"), get("end_date")
        if end and start and end < start:
            raise serializers.ValidationError({"end_date": ["Must be on or after the start date."]})
        freq = get("frequency")
        # Clear fields that don't apply to the frequency, but only when they
        # hold something: an amount-only edit must not look like a new timetable.
        unused = []
        if freq != "WEEKLY":
            unused.append("by_weekday")
        if freq in ("DAILY", "WEEKLY"):
            unused.append("by_month_day")
        if freq != "YEARLY":
            unused.append("by_month")
        for key in unused:
            if get(key) is not None:
                attrs[key] = None
        target = get("target_type")
        if target == "INCOME" and get("nature"):
            attrs["nature"] = ""
        return attrs


class UpcomingSerializer(serializers.ModelSerializer):
    rule_id = serializers.UUIDField(source="rule.id", read_only=True)
    description = serializers.CharField(source="rule.description", read_only=True)
    target_type = serializers.CharField(source="rule.target_type", read_only=True)
    amount_varies = serializers.BooleanField(source="rule.amount_varies", read_only=True)
    frequency = serializers.CharField(source="rule.frequency", read_only=True)
    category = serializers.SerializerMethodField()
    schedule_text = serializers.SerializerMethodField()
    transaction_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = UpcomingItem
        fields = [
            "id",
            "rule_id",
            "description",
            "target_type",
            "amount_varies",
            "frequency",
            "category",
            "schedule_text",
            "due_date",
            "expected_amount",
            "status",
            "transaction_id",
            "acted_at",
        ]

    def get_category(self, obj) -> dict | None:
        return _ref(obj.rule.category)

    def get_schedule_text(self, obj) -> str:
        return schedule_text(obj.rule)


class ConfirmSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    txn_date = serializers.DateField(required=False)
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = getattr(self.context.get("request"), "household", None)
        if household is not None:
            self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
                household=household
            )

    def validate_amount(self, value):
        if value <= 0 or value > MAX_AMOUNT:
            raise serializers.ValidationError("Must be between ₹0.01 and ₹10,00,00,000.")
        return value
