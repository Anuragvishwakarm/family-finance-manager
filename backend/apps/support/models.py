"""
Family Support & Money Transfer (design 2.11, 5.7, W10–W12).

A CONTRIBUTOR is someone who sends or receives family money (a son in
Bengaluru, a mother in Varanasi). A TRANSFER records one movement:

* INBOUND  – this household receives. Nothing counts until a RECEIPT confirms
             money arrived; each receipt posts one SUPPORT_IN ledger row.
* OUTBOUND – this household sends. Once SENT it posts one SUPPORT_OUT row on
             the transfer date (cash flow, never an expense or a budget item).
* INTERNAL – both people are in this household. No ledger row at all: the
             household's money did not change (salary is already income).
"""

from django.db import models
from django.db.models import F, Q

from apps.core.models import HouseholdOwnedModel


class Contributor(HouseholdOwnedModel):
    class Relationship(models.TextChoices):
        FATHER = "FATHER", "Father"
        MOTHER = "MOTHER", "Mother"
        SPOUSE = "SPOUSE", "Spouse"
        SON = "SON", "Son"
        DAUGHTER = "DAUGHTER", "Daughter"
        BROTHER = "BROTHER", "Brother"
        SISTER = "SISTER", "Sister"
        OTHER = "OTHER", "Other"

    class Role(models.TextChoices):
        SENDER = "SENDER", "Sends money"
        RECEIVER = "RECEIVER", "Receives money"
        BOTH = "BOTH", "Sends and receives"

    name = models.CharField(max_length=80)
    relationship = models.CharField(max_length=10, choices=Relationship.choices)
    relationship_note = models.CharField(max_length=60, blank=True)
    city = models.CharField(max_length=60, blank=True)
    party_role = models.CharField(max_length=10, choices=Role.choices, default=Role.BOTH)
    family_person = models.ForeignKey(
        "households.FamilyPerson",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "family_contributors"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["household", "name", "city"], name="contributors_name_city_uniq"
            ),
            models.UniqueConstraint(
                fields=["id", "household"], name="contributors_id_household_uniq"
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.city})" if self.city else self.name


class Transfer(HouseholdOwnedModel):
    class Direction(models.TextChoices):
        INBOUND = "INBOUND", "Received by us"
        OUTBOUND = "OUTBOUND", "Sent by us"
        INTERNAL = "INTERNAL", "Within the family here"

    class Method(models.TextChoices):
        UPI = "UPI", "UPI"
        NEFT = "NEFT", "NEFT"
        IMPS = "IMPS", "IMPS"
        BANK_TRANSFER = "BANK_TRANSFER", "Bank transfer"
        CASH = "CASH", "Cash"

    class Purpose(models.TextChoices):
        HOUSEHOLD_EXPENSES = "HOUSEHOLD_EXPENSES", "Household expenses"
        RATION = "RATION", "Ration"
        BILLS = "BILLS", "Bills"
        MEDICAL = "MEDICAL", "Medical"
        EDUCATION = "EDUCATION", "Education"
        FAMILY_SUPPORT = "FAMILY_SUPPORT", "Family support"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Not sent yet"
        SENT = "SENT", "Sent"
        PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partly received"
        RECEIVED = "RECEIVED", "Received"
        CANCELLED = "CANCELLED", "Cancelled"

    direction = models.CharField(max_length=8, choices=Direction.choices)
    sender = models.ForeignKey(Contributor, on_delete=models.PROTECT, related_name="+")
    receiver = models.ForeignKey(Contributor, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    transfer_date = models.DateField()
    applicable_month = models.DateField()  # 1st of the month the money is meant for
    method = models.CharField(max_length=14, choices=Method.choices)
    reference_id = models.CharField(max_length=64, blank=True)
    purpose = models.CharField(
        max_length=20, choices=Purpose.choices, default=Purpose.HOUSEHOLD_EXPENSES
    )
    purpose_note = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    amount_received = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    note = models.CharField(max_length=300, blank=True)
    sent_txn = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "family_support_transfers"
        ordering = ["-transfer_date", "-created_at"]
        indexes = [
            models.Index(fields=["household", "applicable_month"]),
            models.Index(fields=["household", "transfer_date"]),
            models.Index(fields=["household", "sender"]),
            models.Index(fields=["household", "receiver"]),
            models.Index(fields=["household", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["id", "household"], name="transfers_id_household_uniq"),
            models.UniqueConstraint(
                fields=["household", "method", "reference_id"],
                condition=~Q(reference_id="") & ~Q(status="CANCELLED"),
                name="transfers_reference_uniq",
            ),
            models.CheckConstraint(condition=~Q(sender=F("receiver")), name="transfers_two_people"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="transfers_amount_positive"),
            models.CheckConstraint(
                condition=Q(amount_received__gte=0, amount_received__lte=F("amount")),
                name="transfers_received_le_amount",
            ),
            models.CheckConstraint(
                condition=Q(applicable_month__day=1), name="transfers_month_first_day"
            ),
        ]

    @property
    def pending(self):
        if self.direction != self.Direction.INBOUND or self.status == self.Status.CANCELLED:
            return 0
        return self.amount - self.amount_received


class Receipt(HouseholdOwnedModel):
    transfer = models.ForeignKey(Transfer, on_delete=models.PROTECT, related_name="receipts")
    received_date = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_by = models.ForeignKey(
        Contributor, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    note = models.CharField(max_length=200, blank=True)
    transaction = models.OneToOneField(
        "ledger.Transaction", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    is_void = models.BooleanField(default=False)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "family_support_receipts"
        ordering = ["received_date", "created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="receipts_amount_positive")
        ]
