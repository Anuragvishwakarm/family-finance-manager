from rest_framework import serializers

from .models import Category, PaymentMethod


class CategorySerializer(serializers.ModelSerializer):
    parent_id = serializers.PrimaryKeyRelatedField(
        source="parent", queryset=Category.objects.none(), allow_null=True, required=False
    )

    class Meta:
        model = Category
        fields = [
            "id",
            "parent_id",
            "kind",
            "name",
            "default_nature",
            "icon",
            "colour",
            "sort_order",
            "is_system",
            "is_archived",
        ]
        read_only_fields = ["is_system", "is_archived"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if household is not None:
            # Only top-level categories of THIS household can be a parent.
            self.fields["parent_id"].queryset = Category.objects.filter(
                household=household, parent__isnull=True
            )
        if self.instance is not None:
            # Moving a category between parents or kinds would rewrite history.
            self.fields["kind"].read_only = True
            self.fields["parent_id"].read_only = True

    def validate(self, attrs):
        parent = attrs.get("parent", getattr(self.instance, "parent", None))
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        if parent is not None and parent.kind != kind:
            raise serializers.ValidationError(
                {"parent_id": ["A subcategory must be the same kind as its category."]}
            )
        name = attrs.get("name")
        if name is not None:
            name = attrs["name"] = name.strip()
            household = self.context["request"].household
            clash = Category.objects.filter(
                household=household, parent=parent, kind=kind, name__iexact=name
            )
            if self.instance is not None:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError(
                    {"name": ["A category with this name already exists here."]}
                )
        return attrs


class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = ["id", "type", "label", "is_active", "sort_order"]

    def validate_label(self, value):
        value = value.strip()
        household = self.context["request"].household
        clash = PaymentMethod.objects.filter(household=household, label__iexact=value)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A payment method with this name already exists.")
        return value
