from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import PaymentMethod
from apps.households.models import FamilyPerson
from apps.ledger.models import MAX_AMOUNT
from apps.ledger.serializers import household_today

from . import services
from .models import Loan, LoanInstallment, LoanPayment, LoanRateChange


def _household(serializer):
    return getattr(serializer.context.get("request"), "household", None)


def Money(**kw):  # noqa: N802 - reads like a field type
    return serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0.01"), max_value=MAX_AMOUNT, **kw
    )


def Rate(**kw):  # noqa: N802
    return serializers.DecimalField(
        max_digits=6, decimal_places=3, min_value=Decimal("0"), max_value=Decimal("60"), **kw
    )


class _ScopedFields:
    """Limit person / payment-method choices to the request's household."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        household = _household(self)
        if household is None:
            return
        for name, model in (
            ("borrower_person_id", FamilyPerson),
            ("payment_method_id", PaymentMethod),
        ):
            if name in self.fields:
                self.fields[name].queryset = model.objects.filter(household=household)


class InstallmentSerializer(serializers.ModelSerializer):
    paid = serializers.SerializerMethodField()

    class Meta:
        model = LoanInstallment
        fields = [
            "id",
            "installment_no",
            "schedule_version",
            "due_date",
            "opening_balance",
            "emi_amount",
            "principal_component",
            "interest_component",
            "closing_balance",
            "status",
            "paid",
        ]

    def get_paid(self, obj) -> str:
        if obj.status == LoanInstallment.Status.SCHEDULED:
            return "0.00"
        return str(services.paid_on_row(obj)["total"])


class PaymentSerializer(serializers.ModelSerializer):
    installment_no = serializers.IntegerField(source="installment.installment_no", default=None)
    payment_method = serializers.CharField(source="payment_method.label", default=None)
    created_by_name = serializers.CharField(source="created_by.full_name", default=None)

    class Meta:
        model = LoanPayment
        fields = [
            "id",
            "payment_date",
            "payment_type",
            "installment_no",
            "amount",
            "principal_amount",
            "interest_amount",
            "charges_amount",
            "prepayment_option",
            "split_source",
            "payment_method",
            "reference_no",
            "is_void",
            "created_by_name",
        ]


class RateChangeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanRateChange
        fields = ["id", "effective_date", "old_rate", "new_rate", "keep"]


class LoanSerializer(_ScopedFields, serializers.ModelSerializer):
    """List and detail. Terms are set on creation; later changes go through
    payments, prepayments and rate changes so the schedule stays right."""

    borrower_person_id = serializers.PrimaryKeyRelatedField(
        source="borrower_person",
        queryset=FamilyPerson.objects.none(),
        allow_null=True,
        required=False,
    )
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )
    borrower_name = serializers.CharField(
        source="borrower_person.name", default=None, read_only=True
    )
    label = serializers.CharField(source="__str__", read_only=True)
    loan_type_label = serializers.CharField(source="get_loan_type_display", read_only=True)
    figures = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = [
            "id",
            "label",
            "loan_type",
            "loan_type_label",
            "lender_name",
            "account_last4",
            "borrower_person_id",
            "borrower_name",
            "principal_amount",
            "is_running",
            "opening_outstanding",
            "opening_date",
            "annual_rate",
            "interest_method",
            "tenure_months",
            "emi_amount",
            "first_emi_date",
            "emi_day",
            "disbursement_date",
            "record_disbursement",
            "payment_method_id",
            "status",
            "closed_on",
            "notes",
            "version",
            "figures",
        ]
        read_only_fields = [
            "principal_amount",
            "is_running",
            "opening_outstanding",
            "opening_date",
            "annual_rate",
            "interest_method",
            "tenure_months",
            "emi_amount",
            "first_emi_date",
            "emi_day",
            "disbursement_date",
            "record_disbursement",
            "status",
            "closed_on",
            "version",
        ]

    def get_figures(self, obj) -> dict:
        snap = services.snapshot(obj)
        nxt = snap.pop("next_installment")
        snap["next_installment"] = InstallmentSerializer(nxt).data if nxt else None
        return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in snap.items()}

    def validate_account_last4(self, value):
        if value and (len(value) != 4 or not value.isdigit()):
            raise serializers.ValidationError("Only the last 4 digits.")
        return value


class LoanCreateSerializer(_ScopedFields, serializers.Serializer):
    loan_type = serializers.ChoiceField(choices=Loan.Type.choices)
    lender_name = serializers.CharField(max_length=80)
    account_last4 = serializers.CharField(max_length=4, required=False, allow_blank=True)
    borrower_person_id = serializers.PrimaryKeyRelatedField(
        source="borrower_person",
        queryset=FamilyPerson.objects.none(),
        allow_null=True,
        required=False,
    )
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )
    principal_amount = Money()
    is_running = serializers.BooleanField(default=False)
    # Running loans: what is still owed today and the months left.
    opening_outstanding = Money(required=False)
    opening_date = serializers.DateField(required=False)
    annual_rate = Rate()
    interest_method = serializers.ChoiceField(
        choices=Loan.Method.choices, default=Loan.Method.REDUCING
    )
    tenure_months = serializers.IntegerField(min_value=1, max_value=600)
    emi_amount = Money(required=False, allow_null=True)
    first_emi_date = serializers.DateField()
    disbursement_date = serializers.DateField(required=False, allow_null=True)
    record_disbursement = serializers.BooleanField(default=False)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def validate(self, attrs):
        running = attrs.get("is_running")
        if running:
            if not attrs.get("opening_outstanding"):
                raise serializers.ValidationError(
                    {"opening_outstanding": ["How much is still owed today?"]}
                )
            if attrs["opening_outstanding"] > attrs["principal_amount"]:
                raise serializers.ValidationError(
                    {"opening_outstanding": ["Cannot be more than the original loan amount."]}
                )
            attrs.setdefault("opening_date", household_today(_household(self)))
            attrs["record_disbursement"] = False
        else:
            attrs["opening_outstanding"] = attrs["principal_amount"]
            attrs["opening_date"] = attrs.get("disbursement_date") or attrs["first_emi_date"]
        if attrs["first_emi_date"] < attrs["opening_date"] and not running:
            raise serializers.ValidationError(
                {"first_emi_date": ["The first EMI comes after the loan is received."]}
            )
        if attrs.get("interest_method") == Loan.Method.FLAT:
            attrs.pop("emi_amount", None)  # flat EMI is fixed by the formula
        attrs["emi_day"] = attrs["first_emi_date"].day
        return attrs


class PreviewSerializer(LoanCreateSerializer):
    loan_type = serializers.ChoiceField(choices=Loan.Type.choices, required=False)
    lender_name = serializers.CharField(max_length=80, required=False)


class LoanPaySerializer(_ScopedFields, serializers.Serializer):
    installment_id = serializers.PrimaryKeyRelatedField(
        source="installment", queryset=LoanInstallment.objects.none(), required=False
    )
    payment_date = serializers.DateField()
    amount = Money(required=False)
    principal_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )
    interest_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )
    charges_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )
    payment_method_id = serializers.PrimaryKeyRelatedField(
        source="payment_method",
        queryset=PaymentMethod.objects.none(),
        allow_null=True,
        required=False,
    )
    reference_no = serializers.CharField(max_length=64, required=False, allow_blank=True)

    def __init__(self, *args, loan=None, **kwargs):
        super().__init__(*args, **kwargs)
        if loan is not None:
            self.fields["installment_id"].queryset = services.current_rows(loan)

    def validate_payment_date(self, value):
        if value > household_today(_household(self)):
            raise serializers.ValidationError("A payment cannot be in the future.")
        return value


class PrepaySerializer(LoanPaySerializer):
    amount = Money()
    prepayment_option = serializers.ChoiceField(choices=LoanPayment.Option.choices)
    preview = serializers.BooleanField(default=False)


class RateChangeInputSerializer(serializers.Serializer):
    effective_date = serializers.DateField()
    new_rate = Rate()
    keep = serializers.ChoiceField(choices=LoanRateChange.Keep.choices, default="EMI")
    preview = serializers.BooleanField(default=False)


class CloseSerializer(LoanPaySerializer):
    preview = serializers.BooleanField(default=False)
