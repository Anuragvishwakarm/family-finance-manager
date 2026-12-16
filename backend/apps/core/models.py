"""
Base model classes that every app builds on (design part 5.1 conventions).
"""

from django.conf import settings
from django.db import models

from .ids import uuid7


class UUIDModel(models.Model):
    """Primary key is a time-ordered UUIDv7 instead of 1, 2, 3..."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class HouseholdQuerySet(models.QuerySet):
    def for_household(self, household_id):
        """Lock 1: always filter by household in Python code too."""
        return self.filter(household_id=household_id)


class HouseholdOwnedModel(UUIDModel, TimeStampedModel):
    """
    Any row that belongs to one household. Its table must also get an RLS
    policy in a migration (see apps.core.rls.household_rls).
    """

    household = models.ForeignKey(
        "households.Household", on_delete=models.PROTECT, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    objects = HouseholdQuerySet.as_manager()

    class Meta:
        abstract = True
