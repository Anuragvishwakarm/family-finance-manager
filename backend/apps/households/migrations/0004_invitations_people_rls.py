"""
Row-Level Security for invitations and family people, plus "same household"
foreign keys so an invitation cannot offer another household's role and a
family person cannot be linked to another household's member.
"""

from django.db import migrations

from apps.core.rls import household_rls


class Migration(migrations.Migration):
    dependencies = [("households", "0003_invitations_people")]

    operations = [
        household_rls("invitations"),
        household_rls("family_people"),
        migrations.RunSQL(
            sql=(
                "ALTER TABLE invitations ADD CONSTRAINT invitations_role_same_household "
                "FOREIGN KEY (role_id, household_id) REFERENCES roles (id, household_id)"
            ),
            reverse_sql="ALTER TABLE invitations DROP CONSTRAINT invitations_role_same_household",
        ),
        migrations.RunSQL(
            sql=(
                "ALTER TABLE family_people ADD CONSTRAINT people_member_same_household "
                "FOREIGN KEY (member_id, household_id) "
                "REFERENCES household_members (id, household_id)"
            ),
            reverse_sql="ALTER TABLE family_people DROP CONSTRAINT people_member_same_household",
        ),
    ]
