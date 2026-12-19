"""
Loans and EMIs (design 2.9, 5.5, 10.5).

A LOAN holds the terms. Its SCHEDULE is a list of instalments; when a
prepayment, a rate change or a bank-statement split changes the future, the
unpaid instalments are marked SUPERSEDED and a new schedule version is added
(paid rows are never touched). A PAYMENT posts to the ledger: interest and
charges as one EXPENSE row, principal as one LOAN_PRINCIPAL row (repaying debt
is not an expense).
"""

from django.db import models
from django.db.models import F, Q

from apps.core.models import HouseholdOwnedModel


class Loan(HouseholdOwnedModel):
    class Type(models.TextChoices):
        HOME = "HOME", "Home loan"
        CAR = "CAR", "Car loan"
        BIKE = "BIKE", "Two-wheeler loan"
        PERSONAL = "PERSONAL", "Personal loan"
        EDUCATION = "EDUCATION", "Education loan"
        CONSUMER = "CONSUMER", "Consumer durable loan"
        GOLD = "GOLD", "Gold loan"
        OTHER = "OTHER", "Other loan"

    class Method(models.TextChoices):
        REDUCING = "REDUCING", "Reducing balance"
        FLAT = "FLAT", "Flat rate"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        CLOSED = "CLOSED", "Closed"
        FORECLOSED = "FORECLOSED", "Foreclosed"

    loan_type = models.CharField(max_length=12, choices=Type.choices)
    lender_name = models.CharField(max_length=80)
    account_last4 = models.CharField(max_length=4, blank=True)
    borrower_person = models.ForeignKey(
        "households.FamilyPerson", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2)
    # For a loan that is "already running": what is still owed on opening_date.
    is_running = models.BooleanField(default=False)
    opening_outstanding = models.DecimalField(max_digits=14, decimal_places=2)
    opening_date = models.DateField()
    annual_rate = models.DecimalField(max_digits=6, decimal_places=3)
    interest_method = models.CharField(max_length=10, choices=Method.choices)
    tenure_months = models.PositiveSmallIntegerField()  # months left from opening_date
    emi_amount = models.DecimalField(max_digits=14, decimal_places=2)
    first_emi_date = models.DateField()
    emi_day = models.PositiveSmallIntegerField()
    disbursement_date = models.DateField(null=True, blank=True)
    record_disbursement = models.BooleanField(default=False)
    disbursement_txn = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    closed_on = models.DateField(null=True, blank=True)
    schedule_version = models.PositiveIntegerField(default=1)
    notes = models.CharField(max_length=300, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "loans"
        ordering = ["status", "-opening_outstanding"]
        indexes = [models.Index(fields=["household", "status"])]
        constraints = [
            models.UniqueConstraint(fields=["id", "household"], name="loans_id_household_uniq"),
            models.CheckConstraint(
                condition=Q(principal_amount__gt=0)
                & Q(opening_outstanding__gt=0)
                & Q(opening_outstanding__lte=F("principal_amount")),
                name="loans_amounts_valid",
            ),
            models.CheckConstraint(
                condition=Q(annual_rate__gte=0, annual_rate__lte=60), name="loans_rate_range"
            ),
            models.CheckConstraint(
                condition=Q(emi_day__gte=1, emi_day__lte=31), name="loans_emi_day_range"
            ),
            models.CheckConstraint(condition=Q(emi_amount__gt=0), name="loans_emi_positive"),
        ]

    def __str__(self):
        return f"{self.get_loan_type_display()} - {self.lender_name}"


class LoanInstallment(HouseholdOwnedModel):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Part paid"
        PAID = "PAID", "Paid"
        SUPERSEDED = "SUPERSEDED", "Replaced"

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="installments")
    schedule_version = models.PositiveIntegerField()
    installment_no = models.PositiveSmallIntegerField()
    due_date = models.DateField()
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2)
    emi_amount = models.DecimalField(max_digits=14, decimal_places=2)
    principal_component = models.DecimalField(max_digits=14, decimal_places=2)
    interest_component = models.DecimalField(max_digits=14, decimal_places=2)
    closing_balance = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SCHEDULED)
    superseded_by = models.PositiveIntegerField(null=True, blank=True)  # schedule version

    class Meta:
        db_table = "loan_installments"
        ordering = ["installment_no", "schedule_version"]
        indexes = [models.Index(fields=["household", "due_date", "status"])]
        constraints = [
            models.UniqueConstraint(
                fields=["loan", "schedule_version", "installment_no"], name="loan_inst_uniq"
            ),
            models.UniqueConstraint(fields=["id", "household"], name="loan_inst_id_household_uniq"),
        ]


class LoanPayment(HouseholdOwnedModel):
    class Type(models.TextChoices):
        EMI = "EMI", "EMI"
        PREPAYMENT = "PREPAYMENT", "Prepayment"
        FORECLOSURE = "FORECLOSURE", "Foreclosure"
        CHARGES = "CHARGES", "Charges"

    class Option(models.TextChoices):
        REDUCE_TENURE = "REDUCE_TENURE", "Reduce tenure"
        REDUCE_EMI = "REDUCE_EMI", "Reduce EMI"

    class Split(models.TextChoices):
        SCHEDULE = "SCHEDULE", "From schedule"
        USER_OVERRIDE = "USER_OVERRIDE", "From bank statement"

    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name="payments")
    installment = models.ForeignKey(
        LoanInstallment, on_delete=models.PROTECT, null=True, blank=True, related_name="payments"
    )
    payment_date = models.DateField()
    payment_type = models.CharField(max_length=12, choices=Type.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    principal_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    interest_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    charges_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    prepayment_option = models.CharField(max_length=14, choices=Option.choices, blank=True)
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    reference_no = models.CharField(max_length=64, blank=True)
    split_source = models.CharField(max_length=14, choices=Split.choices, default=Split.SCHEDULE)
    # Undo support: the schedule version and EMI before this payment changed them.
    version_before = models.PositiveIntegerField()
    emi_before = models.DecimalField(max_digits=14, decimal_places=2)
    expense_txn = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    principal_txn = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    is_void = models.BooleanField(default=False)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "loan_payments"
        ordering = ["-payment_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    amount=F("principal_amount") + F("interest_amount") + F("charges_amount")
                ),
                name="loan_payment_parts_add_up",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0)
                & Q(principal_amount__gte=0)
                & Q(interest_amount__gte=0)
                & Q(charges_amount__gte=0),
                name="loan_payment_amounts_valid",
            ),
        ]


class LoanRateChange(HouseholdOwnedModel):
    class Keep(models.TextChoices):
        EMI = "EMI", "Keep EMI (tenure changes)"
        TENURE = "TENURE", "Keep tenure (EMI changes)"

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="rate_changes")
    effective_date = models.DateField()
    old_rate = models.DecimalField(max_digits=6, decimal_places=3)
    new_rate = models.DecimalField(max_digits=6, decimal_places=3)
    keep = models.CharField(max_length=6, choices=Keep.choices)
    schedule_version = models.PositiveIntegerField()

    class Meta:
        db_table = "loan_rate_changes"
        ordering = ["-effective_date"]
        constraints = [
            models.UniqueConstraint(fields=["loan", "effective_date"], name="loan_rate_change_uniq")
        ]
