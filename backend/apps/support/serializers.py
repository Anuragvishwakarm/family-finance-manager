from decimal import Decimal

from rest_framework import serializers

from apps.households.models import FamilyPerson
from apps.ledger.calculations import month_start
from apps.ledger.models import MAX_AMOUNT
from apps.ledger.serializers import household_today

from .models import Contributor, Receipt, Transfer

D, S = Transfer.Direction, Transfer.Status


def _household(serializer):
    return getattr(serializer.context.get("request"), "household", None)


def Money(**kw):  # noqa: N802 - reads like a field type
    return serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), max_value=MAX_AMOUNT, **kw
    )


class ContributorSerializer(serializers.ModelSerializer):
    family_person_id = serializers.PrimaryKeyRelatedField(
        source="family_person",
        queryset=FamilyPerson.objects.none(),
        allow_null=True,
        required=False,
    )
    family_person_name = serializers.CharField(
        source="family_person.name", default=None, read_only=True
    )
    relationship_label = serializers.CharField(source="get_relationship_display", read_only=True)
    label = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Contributor
        fields = [
            "id",
            "label",
            "name",
            "relationship",
            "relationship_label",
            "relationship_note",
            "city",
            "party_role",
            "family_person_id",
            "family_person_name",
            "phone",
            "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is not None:
            self.fields["family_person_id"].queryset = FamilyPerson.objects.filter(
                household=household
            )

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", "")).strip()
        city = attrs.get("city", getattr(self.instance, "city", "")).strip()
        qs = Contributor.objects.filter(
            household=_household(self), name__iexact=name, city__iexact=city
        )
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                {"name": ["This person is already in your list. Add the city to tell them apart."]}
            )
        if "name" in attrs:
            attrs["name"] = name
        if "city" in attrs:
            attrs["city"] = city
        return attrs


class _PersonField(serializers.PrimaryKeyRelatedField):
    def __init__(self, **kw):
        super().__init__(queryset=Contributor.objects.none(), **kw)


class _People:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is None:
            return
        people = Contributor.objects.filter(household=household)
        for name in ("sender_id", "receiver_id", "received_by_id"):
            if name in self.fields:
                self.fields[name].queryset = people


def _person(c):
    return {
        "id": str(c.id),
        "name": c.name,
        "city": c.city,
        "relationship": c.get_relationship_display(),
    }


class ReceiptSerializer(serializers.ModelSerializer):
    received_by = serializers.CharField(source="received_by.name", default=None)
    created_by_name = serializers.CharField(source="created_by.full_name", default=None)

    class Meta:
        model = Receipt
        fields = [
            "id",
            "received_date",
            "amount",
            "received_by",
            "note",
            "is_void",
            "created_by_name",
        ]


class TransferSerializer(serializers.ModelSerializer):
    sender = serializers.SerializerMethodField()
    receiver = serializers.SerializerMethodField()
    direction_label = serializers.CharField(source="get_direction_display", read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    purpose_label = serializers.CharField(source="get_purpose_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    pending = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    receipts = ReceiptSerializer(many=True, read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", default=None)

    class Meta:
        model = Transfer
        fields = [
            "id",
            "direction",
            "direction_label",
            "sender",
            "receiver",
            "amount",
            "transfer_date",
            "applicable_month",
            "method",
            "method_label",
            "reference_id",
            "purpose",
            "purpose_label",
            "purpose_note",
            "status",
            "status_label",
            "amount_received",
            "pending",
            "note",
            "version",
            "receipts",
            "created_by_name",
            "created_at",
        ]

    def get_sender(self, obj) -> dict:
        return _person(obj.sender)

    def get_receiver(self, obj) -> dict:
        return _person(obj.receiver)


class TransferWriteSerializer(_People, serializers.Serializer):
    direction = serializers.ChoiceField(choices=D.choices)
    sender_id = _PersonField(source="sender")
    receiver_id = _PersonField(source="receiver")
    amount = Money()
    transfer_date = serializers.DateField()
    applicable_month = serializers.DateField(required=False)
    method = serializers.ChoiceField(choices=Transfer.Method.choices)
    reference_id = serializers.CharField(max_length=64, required=False, allow_blank=True)
    purpose = serializers.ChoiceField(choices=Transfer.Purpose.choices, required=False)
    purpose_note = serializers.CharField(max_length=120, required=False, allow_blank=True)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)
    # Outbound only: PENDING = planned, SENT = already sent (default).
    status = serializers.ChoiceField(choices=[S.PENDING, S.SENT], required=False)
    # Inbound only: the date it reached us, to confirm the full amount now.
    received_on = serializers.DateField(required=False, allow_null=True)

    def validate_reference_id(self, value):
        return value.strip().upper()

    def validate_applicable_month(self, value):
        return month_start(value)

    def validate(self, attrs):
        current = self.instance

        def get(key):
            return attrs.get(key, getattr(current, key, None))

        sender, receiver = get("sender"), get("receiver")
        if sender is not None and receiver is not None and sender.pk == receiver.pk:
            raise serializers.ValidationError({"receiver_id": ["Pick two different people."]})
        for key in ("sender", "receiver"):
            person = attrs.get(key)
            if person is not None and not person.is_active:
                raise serializers.ValidationError(
                    {f"{key}_id": ["This person is archived. Make them active first."]}
                )
        today = household_today(_household(self))
        planned = get("status") == S.PENDING
        if "transfer_date" in attrs and attrs["transfer_date"] > today and not planned:
            raise serializers.ValidationError(
                {"transfer_date": ["Only planned transfers can have a future date."]}
            )
        if current is None and "applicable_month" not in attrs:
            attrs["applicable_month"] = month_start(attrs["transfer_date"])
        if "status" in attrs and get("direction") != D.OUTBOUND:
            attrs.pop("status")
        received_on = attrs.get("received_on")
        if received_on:
            if get("direction") != D.INBOUND:
                attrs.pop("received_on")
            elif received_on < get("transfer_date") or received_on > today:
                raise serializers.ValidationError(
                    {"received_on": ["Between the sent date and today."]}
                )
        return attrs


class TransferUpdateSerializer(TransferWriteSerializer):
    direction = serializers.ChoiceField(choices=D.choices, required=False)
    sender_id = _PersonField(source="sender", required=False)
    receiver_id = _PersonField(source="receiver", required=False)
    amount = Money(required=False)
    transfer_date = serializers.DateField(required=False)
    method = serializers.ChoiceField(choices=Transfer.Method.choices, required=False)
    version = serializers.IntegerField(required=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        attrs.pop("received_on", None)
        attrs.pop("status", None)
        attrs.pop("version", None)
        return attrs


class ReceiptInputSerializer(_People, serializers.Serializer):
    received_date = serializers.DateField()
    amount = Money(required=False)
    received_by_id = _PersonField(source="received_by", required=False, allow_null=True)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_received_date(self, value):
        if value > household_today(_household(self)):
            raise serializers.ValidationError("Cannot be in the future.")
        return value


class MarkSentSerializer(serializers.Serializer):
    sent_on = serializers.DateField(required=False, allow_null=True)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=200, required=False, allow_blank=True)
