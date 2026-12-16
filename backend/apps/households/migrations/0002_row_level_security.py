"""
Row-Level Security for the household tables (design decision D5, lock 2).

Plain-language summary of each rule:

  households                 You can see a household if it is the one chosen for
                             this request, or if you are an active member of it
                             (needed for the "my households" list). You can only
                             write the household chosen for this request.
  household_members          You can see members of the chosen household, plus your
                             own membership rows (needed for the membership check
                             that happens BEFORE a household is chosen).
  roles                      Roles of the chosen household, plus roles of households
                             you belong to (to show "my role" in the list).
  role_permissions           Visible only if the role it belongs to is visible.
  member_permission_overrides  Visible only if the member it belongs to is in the
                             chosen household.
  household_settings         Only the chosen household.

It also adds a composite foreign key so a member can never point at a role of a
different household: (role_id, household_id) must match a row in roles.
"""

from django.db import migrations

from apps.core.rls import CURRENT_HOUSEHOLD, CURRENT_USER, enable_rls, household_rls

MY_HOUSEHOLDS = (
    "SELECT m.household_id FROM household_members m "
    f"WHERE m.user_id = {CURRENT_USER} AND m.status = 'ACTIVE'"
)


class Migration(migrations.Migration):
    dependencies = [("households", "0001_initial")]

    operations = [
        enable_rls(
            "households",
            using=f"id = {CURRENT_HOUSEHOLD} OR id IN ({MY_HOUSEHOLDS})",
            with_check=f"id = {CURRENT_HOUSEHOLD}",
        ),
        enable_rls(
            "household_members",
            using=f"household_id = {CURRENT_HOUSEHOLD} OR user_id = {CURRENT_USER}",
            with_check=f"household_id = {CURRENT_HOUSEHOLD}",
        ),
        enable_rls(
            "roles",
            using=f"household_id = {CURRENT_HOUSEHOLD} OR household_id IN ({MY_HOUSEHOLDS})",
            with_check=f"household_id = {CURRENT_HOUSEHOLD}",
        ),
        enable_rls(
            "role_permissions",
            using="EXISTS (SELECT 1 FROM roles r WHERE r.id = role_id)",
            with_check=(
                "EXISTS (SELECT 1 FROM roles r WHERE r.id = role_id "
                f"AND r.household_id = {CURRENT_HOUSEHOLD})"
            ),
        ),
        enable_rls(
            "member_permission_overrides",
            using=(
                "EXISTS (SELECT 1 FROM household_members m WHERE m.id = member_id "
                f"AND m.household_id = {CURRENT_HOUSEHOLD})"
            ),
        ),
        household_rls("household_settings"),
        migrations.RunSQL(
            sql=(
                "ALTER TABLE household_members ADD CONSTRAINT members_role_same_household "
                "FOREIGN KEY (role_id, household_id) REFERENCES roles (id, household_id)"
            ),
            reverse_sql="ALTER TABLE household_members DROP CONSTRAINT members_role_same_household",
        ),
    ]
