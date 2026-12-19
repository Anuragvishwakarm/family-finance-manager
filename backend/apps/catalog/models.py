"""
Categories and payment methods (design 2.6 and 5.3).

Every household has its own copy of the default list (see defaults.py), so a
family can rename, add or archive categories without affecting anyone else.
"""

from django.db import models

from apps.core.models import HouseholdOwnedModel


class Kind(models.TextChoices):
    EXPENSE = "EXPENSE", "Expense"
    INCOME = "INCOME", "Income"


class Nature(models.TextChoices):
    REGULAR = "REGULAR", "Regular"
    EXTRA = "EXTRA", "Extra"


class Category(HouseholdOwnedModel):
    """Two levels only: a category (parent is empty) and its subcategories."""

    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=60)
    default_nature = models.CharField(max_length=10, choices=Nature.choices, default=Nature.REGULAR)
    icon = models.CharField(max_length=40, blank=True)
    colour = models.CharField(max_length=9, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    # System categories are used by other modules (Loan Interest, Bank Charges)
    # and cannot be archived.
    is_system = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)

    class Meta:
        db_table = "categories"
        ordering = ["sort_order", "name"]
        constraints = [
            # NULLS NOT DISTINCT: two top-level categories may not share a name.
            models.UniqueConstraint(
                fields=["household", "parent", "kind", "name"],
                name="categories_unique_name_per_parent",
                nulls_distinct=False,
            ),
            models.UniqueConstraint(
                fields=["id", "household"], name="categories_id_household_uniq"
            ),
        ]
        indexes = [models.Index(fields=["household", "kind", "is_archived"])]

    def __str__(self):
        return self.name


class PaymentMethod(HouseholdOwnedModel):
    class Type(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        DEBIT_CARD = "DEBIT_CARD", "Debit card"
        CREDIT_CARD = "CREDIT_CARD", "Credit card"
        NET_BANKING = "NET_BANKING", "Net banking"
        NEFT = "NEFT", "NEFT"
        IMPS = "IMPS", "IMPS"
        RTGS = "RTGS", "RTGS"
        CHEQUE = "CHEQUE", "Cheque"
        WALLET = "WALLET", "Wallet"
        OTHER = "OTHER", "Other"

    type = models.CharField(max_length=20, choices=Type.choices)
    label = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "payment_methods"
        ordering = ["sort_order", "label"]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "label"], name="payment_methods_label_uniq"
            ),
            models.UniqueConstraint(
                fields=["id", "household"], name="payment_methods_id_household_uniq"
            ),
        ]

    def __str__(self):
        return self.label
