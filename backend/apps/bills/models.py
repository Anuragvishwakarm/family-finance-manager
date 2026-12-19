"""
Bills (design 2.7, 5.4, 10.4).

A bill ACCOUNT is the thing you pay every month ("Electricity, BSES, due on
the 10th"). A BILL is one month's bill for it. A PAYMENT pays all or part of a
bill and posts exactly one EXPENSE row to the ledger, so expense totals
include a bill only once it is paid (cash basis).
"""

from django.db import models
from django.db.models import Q

from apps.core.models import HouseholdOwnedModel


class BillAccount(HouseholdOwnedModel):
    provider_name = models.CharField(max_length=80)
    category = models.ForeignKey("catalog.Category", on_delete=models.PROTECT, related_name="+")
    subcategory = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    consumer_number = models.CharField(max_length=40, blank=True)
    usual_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    due_day = models.PositiveSmallIntegerField()
    reminder_days = models.PositiveSmallIntegerField(default=3)
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # Monthly bills are created automatically from this month on.
    start_month = models.DateField()
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "bill_accounts"
        ordering = ["due_day", "provider_name"]
        indexes = [models.Index(fields=["household", "is_active"])]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "provider_name"], name="bill_accounts_name_uniq"
            ),
            models.UniqueConstraint(
                fields=["id", "household"], name="bill_accounts_id_household_uniq"
            ),
            models.CheckConstraint(
                condition=Q(due_day__gte=1, due_day__lte=31), name="bill_accounts_due_day"
            ),
            models.CheckConstraint(
                condition=Q(usual_amount__isnull=True) | Q(usual_amount__gt=0),
                name="bill_accounts_usual_amount_positive",
            ),
        ]

    def __str__(self):
        return self.provider_name


class Bill(HouseholdOwnedModel):
    class Status(models.TextChoices):
        UNPAID = "UNPAID", "Unpaid"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    account = models.ForeignKey(BillAccount, on_delete=models.PROTECT, related_name="bills")
    billing_month = models.DateField()  # always the 1st of the month
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    due_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNPAID)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    is_estimate = models.BooleanField(default=False)  # created from the usual amount
    notes = models.CharField(max_length=300, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "bills"
        ordering = ["due_date", "account__provider_name"]
        indexes = [models.Index(fields=["household", "status", "due_date"])]
        constraints = [
            models.UniqueConstraint(
                fields=["account", "billing_month"], name="bills_one_per_month"
            ),
            models.UniqueConstraint(fields=["id", "household"], name="bills_id_household_uniq"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="bills_amount_positive"),
            models.CheckConstraint(
                condition=Q(amount_paid__gte=0) & Q(amount_paid__lte=models.F("amount")),
                name="bills_paid_within_amount",
            ),
        ]


class BillPayment(HouseholdOwnedModel):
    bill = models.ForeignKey(Bill, on_delete=models.PROTECT, related_name="payments")
    payment_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    reference_no = models.CharField(max_length=64, blank=True)
    transaction = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    is_void = models.BooleanField(default=False)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "bill_payments"
        ordering = ["payment_date", "created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="bill_payments_amount_positive"),
        ]
