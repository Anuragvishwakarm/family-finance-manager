"""
Households are the tenants: every private row in the system belongs to exactly
one household (design part 2.2 and 5.2).
"""

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.core.models import HouseholdOwnedModel, TimeStampedModel, UUIDModel


def default_budget_thresholds():
    return [80, 100]


class Household(UUIDModel, TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        DELETION_PENDING = "DELETION_PENDING", "Deletion pending"

    class PersonalVisibility(models.TextChoices):
        CREATOR_AND_ADMINS = "CREATOR_AND_ADMINS", "Creator and admins"
        ALL_MEMBERS = "ALL_MEMBERS", "All members"

    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, default="INR")
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    fy_start_month = models.PositiveSmallIntegerField(default=4)  # April (Indian FY)
    personal_visibility = models.CharField(
        max_length=20,
        choices=PersonalVisibility.choices,
        default=PersonalVisibility.CREATOR_AND_ADMINS,
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    suspended_reason = models.CharField(max_length=255, blank=True)
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    opening_balance_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )

    class Meta:
        db_table = "households"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(fy_start_month__gte=1, fy_start_month__lte=12),
                name="households_fy_start_month_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["ACTIVE", "SUSPENDED", "DELETION_PENDING"]),
                name="households_status_valid",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_read_only(self) -> bool:
        return self.status != self.Status.ACTIVE


class Permission(UUIDModel):
    """Global list of permission switches (not household-scoped)."""

    code = models.CharField(max_length=64, unique=True)
    module = models.CharField(max_length=32)
    description = models.CharField(max_length=255)

    class Meta:
        db_table = "permissions"
        ordering = ["code"]

    def __str__(self):
        return self.code


class Role(HouseholdOwnedModel):
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=80)
    is_system = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, through="RolePermission", related_name="+")

    class Meta:
        db_table = "roles"
        constraints = [
            models.UniqueConstraint(fields=["household", "code"], name="roles_household_code_uniq"),
            # Needed so other tables can point at (role id, household id) together.
            models.UniqueConstraint(fields=["id", "household"], name="roles_id_household_uniq"),
        ]

    def __str__(self):
        return self.name


class RolePermission(UUIDModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="+")

    class Meta:
        db_table = "role_permissions"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="role_permissions_uniq")
        ]


class HouseholdMember(HouseholdOwnedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        REMOVED = "REMOVED", "Removed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="memberships"
    )
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="members")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    joined_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "household_members"
        constraints = [
            models.UniqueConstraint(
                fields=["household", "user"], name="members_household_user_uniq"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["ACTIVE", "REMOVED"]), name="members_status_valid"
            ),
        ]
        indexes = [models.Index(fields=["user"], name="members_user_idx")]

    def __str__(self):
        return f"{self.user} in {self.household_id}"

    def permission_codes(self) -> frozenset[str]:
        """Role switches plus this member's own on/off overrides."""
        if not hasattr(self, "_permission_codes"):
            codes = set(
                RolePermission.objects.filter(role_id=self.role_id).values_list(
                    "permission__code", flat=True
                )
            )
            for code, allowed in MemberPermissionOverride.objects.filter(member=self).values_list(
                "permission__code", "allowed"
            ):
                (codes.add if allowed else codes.discard)(code)
            self._permission_codes = frozenset(codes)
        return self._permission_codes

    def has_perm(self, code: str) -> bool:
        return code in self.permission_codes()


class MemberPermissionOverride(UUIDModel):
    member = models.ForeignKey(
        HouseholdMember, on_delete=models.CASCADE, related_name="permission_overrides"
    )
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="+")
    allowed = models.BooleanField()

    class Meta:
        db_table = "member_permission_overrides"
        constraints = [
            models.UniqueConstraint(fields=["member", "permission"], name="member_overrides_uniq")
        ]


class HouseholdSettings(models.Model):
    household = models.OneToOneField(
        Household, on_delete=models.CASCADE, primary_key=True, related_name="settings"
    )
    budget_thresholds = ArrayField(
        models.PositiveSmallIntegerField(), default=default_budget_thresholds
    )
    reminder_days_before = models.PositiveSmallIntegerField(default=3)
    email_amounts_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "household_settings"

    def __str__(self):
        return f"Settings for {self.household_id}"
