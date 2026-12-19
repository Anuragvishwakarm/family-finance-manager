"""
Money accounts: where the family's money sits (bank, cash, UPI wallet, credit
card). An income or expense can say which account it came from or went to;
a balance is the opening balance plus those entries plus transfers.

Transfers (ATM withdrawal, paying the card bill, moving savings) are kept
OUT of the ledger on purpose: moving your own money is not income or
spending, so it must never change any total or report.
"""

from django.db import models
from django.db.models import F, Q

from apps.core.models import HouseholdOwnedModel


class MoneyAccount(HouseholdOwnedModel):
    class Kind(models.TextChoices):
        BANK = "BANK", "Bank account"
        CASH = "CASH", "Cash"
        WALLET = "WALLET", "UPI / wallet"
        CREDIT_CARD = "CREDIT_CARD", "Credit card"
        OTHER = "OTHER", "Other"

    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    institution = models.CharField(max_length=80, blank=True)  # SBI, HDFC, Paytm
    last4 = models.CharField(max_length=4, blank=True)  # only the last 4 digits, ever
    holder = models.ForeignKey(
        "households.FamilyPerson", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # For a credit card a positive opening balance is money OWED (shown as a due).
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opening_date = models.DateField()
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    include_in_total = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)
    notes = models.CharField(max_length=300, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "money_accounts"
        ordering = ["is_archived", "kind", "name"]
        constraints = [
            models.UniqueConstraint(fields=["household", "name"], name="money_accounts_name_uniq"),
            models.UniqueConstraint(
                fields=["id", "household"], name="money_accounts_id_household_uniq"
            ),
            models.CheckConstraint(
                condition=Q(last4="") | Q(last4__regex=r"^[0-9]{4}$"),
                name="money_accounts_last4_digits",
            ),
            models.CheckConstraint(
                condition=Q(credit_limit__isnull=True) | Q(credit_limit__gt=0),
                name="money_accounts_limit_positive",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_card(self) -> bool:
        return self.kind == self.Kind.CREDIT_CARD


class AccountTransfer(HouseholdOwnedModel):
    from_account = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name="+")
    to_account = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    transfer_date = models.DateField()
    note = models.CharField(max_length=200, blank=True)
    reference_no = models.CharField(max_length=64, blank=True)
    is_void = models.BooleanField(default=False)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "account_transfers"
        ordering = ["-transfer_date", "-created_at"]
        indexes = [models.Index(fields=["household", "transfer_date"])]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="account_transfers_positive"),
            models.CheckConstraint(
                condition=~Q(from_account=F("to_account")), name="account_transfers_two_accounts"
            ),
        ]
