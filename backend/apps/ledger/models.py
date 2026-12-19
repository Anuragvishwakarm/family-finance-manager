"""
The ledger (design 5.3): ONE table for every real money movement.

Income and expenses are both rows here, told apart by `flow_class`. Later
modules (bills, EMIs, family support, projects) will add rows through the same
service, so every total in the app is computed from one place.

Amounts are always positive; `direction` says whether money came in (+1) or
went out (-1). Rows are never deleted, only "voided", so history stays honest.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import HouseholdOwnedModel

MAX_AMOUNT = 100_000_000  # ₹10,00,00,000 (ten crore), design 2.4


class FlowClass(models.TextChoices):
    INCOME = "INCOME", "Income"
    EXPENSE = "EXPENSE", "Expense"
    SUPPORT_IN = "SUPPORT_IN", "Family support received"
    SUPPORT_OUT = "SUPPORT_OUT", "Family support sent"
    LOAN_PRINCIPAL = "LOAN_PRINCIPAL", "Loan principal repaid"
    LOAN_RECEIVED = "LOAN_RECEIVED", "Loan received"
    ADJUSTMENT = "ADJUSTMENT", "Adjustment"


DIRECTION = {
    FlowClass.INCOME: 1,
    FlowClass.EXPENSE: -1,
    FlowClass.SUPPORT_IN: 1,
    FlowClass.SUPPORT_OUT: -1,
    FlowClass.LOAN_PRINCIPAL: -1,
    FlowClass.LOAN_RECEIVED: 1,
}


class Transaction(HouseholdOwnedModel):
    class Scope(models.TextChoices):
        FAMILY = "FAMILY", "Family"
        PERSONAL = "PERSONAL", "Personal"

    class EntryMode(models.TextChoices):
        QUICK = "QUICK", "Quick"
        DETAILED = "DETAILED", "Detailed"
        SYSTEM = "SYSTEM", "System"

    class SourceType(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        BILL_PAYMENT = "BILL_PAYMENT", "Bill payment"
        LOAN_PAYMENT = "LOAN_PAYMENT", "Loan payment"
        PROJECT_PAYMENT = "PROJECT_PAYMENT", "Project payment"
        SUPPORT_TRANSFER = "SUPPORT_TRANSFER", "Support transfer"
        SUPPORT_RECEIPT = "SUPPORT_RECEIPT", "Support receipt"
        RECURRING = "RECURRING", "Recurring"
        REFUND = "REFUND", "Refund"

    txn_date = models.DateField()
    flow_class = models.CharField(max_length=20, choices=FlowClass.choices)
    direction = models.SmallIntegerField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    # Plain FKs here; the "same household" rule is a composite FK in migration 0002.
    category = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    subcategory = models.ForeignKey(
        "catalog.Category", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    payment_method = models.ForeignKey(
        "catalog.PaymentMethod", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    account = models.ForeignKey(
        "moneyaccounts.MoneyAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    paid_by_person = models.ForeignKey(
        "households.FamilyPerson", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    description = models.CharField(max_length=500, blank=True)
    nature = models.CharField(max_length=10, blank=True)  # REGULAR / EXTRA (expenses)
    scope = models.CharField(max_length=10, choices=Scope.choices, default=Scope.FAMILY)
    entry_mode = models.CharField(max_length=10, choices=EntryMode.choices, default=EntryMode.QUICK)
    source_type = models.CharField(
        max_length=20, choices=SourceType.choices, default=SourceType.MANUAL
    )
    source_id = models.UUIDField(null=True, blank=True)
    reference_no = models.CharField(max_length=64, blank=True)  # UPI / UTR / cheque number
    # Home projects (Phase 10): a project payment is an EXPENSE tagged here.
    project = models.ForeignKey(
        "projects.Project", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    project_cost_line = models.ForeignKey(
        "projects.ProjectCostLine",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    project_milestone = models.ForeignKey(
        "projects.ProjectMilestone",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    is_void = models.BooleanField(default=False)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    void_reason = models.CharField(max_length=200, blank=True)
    version = models.PositiveIntegerField(default=1)  # optimistic lock

    class Meta:
        db_table = "transactions"
        ordering = ["-txn_date", "-created_at"]
        indexes = [
            models.Index(fields=["household", "-txn_date"], name="txn_household_date"),
            models.Index(fields=["household", "flow_class", "txn_date"], name="txn_household_flow"),
            models.Index(fields=["household", "category", "txn_date"], name="txn_household_cat"),
            models.Index(
                fields=["household", "paid_by_person", "txn_date"], name="txn_household_person"
            ),
            models.Index(fields=["household", "project"], name="txn_household_project"),
            models.Index(fields=["household", "account", "txn_date"], name="txn_household_account"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0, amount__lte=MAX_AMOUNT), name="txn_amount_range"
            ),
            models.CheckConstraint(condition=Q(direction__in=[-1, 1]), name="txn_direction_valid"),
            models.CheckConstraint(
                condition=~Q(flow_class__in=["INCOME", "EXPENSE"]) | Q(category__isnull=False),
                name="txn_category_required",
            ),
            models.UniqueConstraint(
                fields=["source_type", "source_id", "flow_class"],
                condition=Q(is_void=False, source_id__isnull=False),
                name="txn_source_posts_once",
            ),
        ]

    def __str__(self):
        return f"{self.flow_class} {self.amount} on {self.txn_date}"
