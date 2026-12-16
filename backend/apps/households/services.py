"""
Business actions for households. Views and other apps call these functions
instead of touching the tables directly (design part 7.2).
"""

from typing import TYPE_CHECKING

from django.db import transaction

from apps.core.ids import uuid7
from apps.core.tenancy import household_context

from .catalog import ADMIN, ROLE_TEMPLATES
from .models import Household, HouseholdMember, HouseholdSettings, Permission, Role, RolePermission

if TYPE_CHECKING:
    from apps.accounts.models import User


def seed_default_roles(household: Household) -> dict[str, Role]:
    """Create Household Admin, Family Member and Viewer for a new household."""
    permissions = {p.code: p for p in Permission.objects.all()}
    roles: dict[str, Role] = {}
    for code, template in ROLE_TEMPLATES.items():
        role = Role.objects.create(
            household=household, code=code, name=template["name"], is_system=True
        )
        RolePermission.objects.bulk_create(
            RolePermission(role=role, permission=permissions[c]) for c in template["permissions"]
        )
        roles[code] = role
    return roles


@transaction.atomic
def create_household(*, user: "User", name: str, **fields) -> Household:
    """
    Create a household with its settings and default roles, and make `user`
    its first Household Admin.

    We choose the new household's id first and switch the tenant context to it,
    so every row we insert passes the Row-Level Security "WITH CHECK" rule.
    """
    household_id = uuid7()
    with household_context(household_id, user_id=user.pk):
        household = Household.objects.create(id=household_id, name=name, created_by=user, **fields)
        HouseholdSettings.objects.create(household=household)
        roles = seed_default_roles(household)
        HouseholdMember.objects.create(
            household=household, user=user, role=roles[ADMIN], created_by=user
        )
    return household


def add_member(
    *, household: Household, user: "User", role_code: str, added_by: "User | None" = None
):
    """
    Add an existing user to a household with one of its roles.
    (The invitation flow in the next phase will call this after acceptance.)
    """
    with household_context(household.id, user_id=getattr(added_by, "pk", None)):
        role = Role.objects.get(household=household, code=role_code)
        return HouseholdMember.objects.create(
            household=household, user=user, role=role, created_by=added_by
        )
