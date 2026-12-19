from rest_framework import serializers

from apps.catalog.models import Category, Kind

from .models import Budget, BudgetLine
from .services import budget_label, period_end


class BudgetLineSerializer(serializers.ModelSerializer):
    category_id = serializers.PrimaryKeyRelatedField(
        source="category", queryset=Category.objects.none()
    )

    class Meta:
        model = BudgetLine
        fields = ["id", "category_id", "amount"]
        read_only_fields = ["id"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        return value


class BudgetSerializer(serializers.ModelSerializer):
    lines = BudgetLineSerializer(many=True, required=False)
    label = serializers.SerializerMethodField()
    period_end = serializers.SerializerMethodField()

    class Meta:
        model = Budget
        fields = [
            "id",
            "period_type",
            "period_start",
            "period_end",
            "year_basis",
            "overall_amount",
            "name",
            "label",
            "lines",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = getattr(self.context.get("request"), "household", None)
        if household is not None:
            self.fields["lines"].child.fields["category_id"].queryset = Category.objects.filter(
                household=household, kind=Kind.EXPENSE
            )
        if self.instance is not None and not isinstance(self.instance, list):
            # The period is what identifies a budget; make a new one (or copy) instead.
            for name in ("period_type", "period_start", "year_basis"):
                self.fields[name].read_only = True

    def get_label(self, obj) -> str:
        return budget_label(obj)

    def get_period_end(self, obj) -> str:
        return period_end(obj).isoformat()

    def validate_overall_amount(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Must be greater than 0.")
        return value

    def validate(self, attrs):
        household = self.context["request"].household
        if self.instance is None:
            start = attrs["period_start"]
            if start.day != 1:
                raise serializers.ValidationError(
                    {"period_start": ["Use the first day of a month."]}
                )
            if attrs["period_type"] == Budget.PeriodType.YEAR:
                basis = attrs.get("year_basis") or Budget.YearBasis.FY
                attrs["year_basis"] = basis
                expected = household.fy_start_month if basis == Budget.YearBasis.FY else 1
                if start.month != expected:
                    raise serializers.ValidationError(
                        {"period_start": ["A yearly budget starts on the first day of its year."]}
                    )
            else:
                attrs["year_basis"] = ""
            clash = Budget.objects.filter(
                household=household, period_type=attrs["period_type"], period_start=start
            )
            if clash.exists():
                raise serializers.ValidationError(
                    {"period_start": ["There is already a budget for this period."]}
                )
        lines = attrs.get("lines")
        if lines is not None:
            cats = [line["category"] for line in lines]
            ids = {c.id for c in cats}
            if len(ids) != len(cats):
                raise serializers.ValidationError(
                    {"lines": ["Each category can appear only once."]}
                )
            for c in cats:
                if c.parent_id in ids:
                    raise serializers.ValidationError(
                        {"lines": [f"{c.name} is already counted in its main category's line."]}
                    )
        overall = attrs.get("overall_amount", getattr(self.instance, "overall_amount", None))
        if lines is not None:
            has_lines = bool(lines)
        else:
            has_lines = self.instance is not None and self.instance.lines.exists()
        if not overall and not has_lines:
            raise serializers.ValidationError(
                {"overall_amount": ["Give an overall amount or at least one category."]}
            )
        return attrs

    def _save_lines(self, budget, lines):
        budget.lines.all().delete()
        BudgetLine.objects.bulk_create(
            [
                BudgetLine(
                    household=budget.household, budget=budget, created_by=budget.created_by, **line
                )
                for line in lines
            ]
        )

    def create(self, validated_data):
        lines = validated_data.pop("lines", [])
        budget = Budget.objects.create(**validated_data)
        self._save_lines(budget, lines)
        return budget

    def update(self, instance, validated_data):
        lines = validated_data.pop("lines", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if lines is not None:
            self._save_lines(instance, lines)
        return instance


class CopyBudgetSerializer(serializers.Serializer):
    period_start = serializers.DateField()
