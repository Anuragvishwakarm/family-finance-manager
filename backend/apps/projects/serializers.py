from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import Category, Kind, PaymentMethod
from apps.households.models import FamilyPerson
from apps.ledger.models import MAX_AMOUNT, Transaction
from apps.ledger.serializers import household_today

from . import services
from .models import Contractor, Project, ProjectCostLine, ProjectMilestone


def _household(serializer):
    return getattr(serializer.context.get("request"), "household", None)


def Money(**kw):  # noqa: N802 - reads like a field type
    return serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), max_value=MAX_AMOUNT, **kw
    )


class ContractorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contractor
        fields = ["id", "name", "trade", "phone", "notes", "is_active"]

    def validate_name(self, value):
        value = value.strip()
        qs = Contractor.objects.filter(household=_household(self), name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("You already have a contractor with this name.")
        return value


class CostLineSerializer(serializers.ModelSerializer):
    estimated_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )

    class Meta:
        model = ProjectCostLine
        fields = [
            "id",
            "line_type",
            "description",
            "quantity",
            "unit",
            "unit_cost",
            "estimated_amount",
            "sort_order",
        ]

    def validate(self, attrs):
        qty = attrs.get("quantity", getattr(self.instance, "quantity", None))
        rate = attrs.get("unit_cost", getattr(self.instance, "unit_cost", None))
        if "estimated_amount" not in attrs and not self.instance:
            if qty is None or rate is None:
                raise serializers.ValidationError(
                    {"estimated_amount": ["Enter an amount, or a quantity and a rate."]}
                )
            attrs["estimated_amount"] = (qty * rate).quantize(Decimal("0.01"))
        return attrs


class MilestoneSerializer(serializers.ModelSerializer):
    planned_amount = Money()

    class Meta:
        model = ProjectMilestone
        fields = ["id", "name", "due_date", "planned_amount", "sort_order"]


class ProjectSerializer(serializers.ModelSerializer):
    contractor_id = serializers.PrimaryKeyRelatedField(
        source="contractor", queryset=Contractor.objects.none(), allow_null=True, required=False
    )
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", queryset=Category.objects.none(), required=False
    )
    subcategory_id = serializers.PrimaryKeyRelatedField(
        source="subcategory", queryset=Category.objects.none(), allow_null=True, required=False
    )
    contractor_name = serializers.CharField(source="contractor.name", default=None, read_only=True)
    category = serializers.SerializerMethodField()
    project_type_label = serializers.CharField(source="get_project_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    estimated_budget = Money(required=False, allow_null=True)
    figures = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "project_type",
            "project_type_label",
            "contractor_id",
            "contractor_name",
            "category_id",
            "subcategory_id",
            "category",
            "estimated_budget",
            "start_date",
            "end_date",
            "status",
            "status_label",
            "notes",
            "version",
            "figures",
        ]
        read_only_fields = ["version"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is None:
            return
        cats = Category.objects.filter(household=household, kind=Kind.EXPENSE, is_archived=False)
        self.fields["category_id"].queryset = cats.filter(parent__isnull=True)
        self.fields["subcategory_id"].queryset = cats.filter(parent__isnull=False)
        self.fields["contractor_id"].queryset = Contractor.objects.filter(household=household)

    def get_category(self, obj) -> str:
        name = obj.category.name
        return f"{name} · {obj.subcategory.name}" if obj.subcategory_id else name

    def get_figures(self, obj) -> dict:
        s = services.summary(obj)
        return {
            "estimate": str(s["estimate"]),
            "actual": str(s["actual"]),
            "remaining": str(s["remaining"]),
            "percent": s["percent"],
            "over_budget": s["over_budget"],
            "payment_count": s["payment_count"],
        }

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        sub = attrs.get("subcategory", getattr(self.instance, "subcategory", None))
        if category is None:
            category = services.default_category(_household(self).id)
            if category is None:
                raise serializers.ValidationError({"category_id": ["Choose a category."]})
            attrs["category"] = category
        if sub is not None and sub.parent_id != category.id:
            if "subcategory" in attrs:
                raise serializers.ValidationError(
                    {"subcategory_id": ["This sub-category belongs to another category."]}
                )
            attrs["subcategory"] = None  # category changed: drop the old sub-category
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": ["Ends before it starts."]})
        return attrs


class ProjectCreateSerializer(ProjectSerializer):
    """New project with its estimate lines and milestones in one go (W9)."""

    cost_lines = CostLineSerializer(many=True, required=False)
    milestones = MilestoneSerializer(many=True, required=False)

    class Meta(ProjectSerializer.Meta):
        fields = [*ProjectSerializer.Meta.fields, "cost_lines", "milestones"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        lines = attrs.get("cost_lines") or []
        if not attrs.get("estimated_budget") and not lines:
            raise serializers.ValidationError(
                {"estimated_budget": ["Enter a total estimate, or add estimate lines."]}
            )
        return attrs


class PaymentInputSerializer(serializers.Serializer):
    txn_date = serializers.DateField()
    amount = Money()
    cost_line_id = serializers.PrimaryKeyRelatedField(
        source="cost_line", queryset=ProjectCostLine.objects.none(), allow_null=True, required=False
    )
    milestone_id = serializers.PrimaryKeyRelatedField(
        source="milestone",
        queryset=ProjectMilestone.objects.none(),
        allow_null=True,
        required=False,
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
    description = serializers.CharField(max_length=200, required=False, allow_blank=True)
    reference_no = serializers.CharField(max_length=64, required=False, allow_blank=True)

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if project is not None:
            self.fields["cost_line_id"].queryset = project.cost_lines.all()
            self.fields["milestone_id"].queryset = project.milestones.all()
        if household is not None:
            self.fields["payment_method_id"].queryset = PaymentMethod.objects.filter(
                household=household
            )
            self.fields["paid_by_person_id"].queryset = FamilyPerson.objects.filter(
                household=household
            )

    def validate_txn_date(self, value):
        if value > household_today(_household(self)):
            raise serializers.ValidationError("A payment cannot be in the future.")
        return value


class ProjectPaymentSerializer(serializers.ModelSerializer):
    payment_method = serializers.CharField(source="payment_method.label", default=None)
    paid_by = serializers.CharField(source="paid_by_person.name", default=None)
    created_by_name = serializers.CharField(source="created_by.full_name", default=None)
    cost_line_id = serializers.UUIDField(source="project_cost_line_id", allow_null=True)
    milestone_id = serializers.UUIDField(source="project_milestone_id", allow_null=True)

    class Meta:
        model = Transaction
        fields = [
            "id",
            "txn_date",
            "amount",
            "description",
            "cost_line_id",
            "milestone_id",
            "payment_method",
            "paid_by",
            "reference_no",
            "is_void",
            "created_by_name",
        ]
