from django.db import migrations

from apps.core.rls import household_rls


def same_household(table, name, column, ref):
    return migrations.RunSQL(
        sql=(
            f"ALTER TABLE {table} ADD CONSTRAINT {name} FOREIGN KEY ({column}, household_id) "
            f"REFERENCES {ref} (id, household_id)"
        ),
        reverse_sql=f"ALTER TABLE {table} DROP CONSTRAINT {name}",
    )


class Migration(migrations.Migration):
    dependencies = [("support", "0001_initial"), ("households", "0005_people_id_household")]

    operations = [
        household_rls("family_contributors"),
        household_rls("family_support_transfers"),
        household_rls("family_support_receipts"),
        same_household(
            "family_contributors",
            "contributors_person_same_household",
            "family_person_id",
            "family_people",
        ),
        same_household(
            "family_support_transfers",
            "transfers_sender_same_household",
            "sender_id",
            "family_contributors",
        ),
        same_household(
            "family_support_transfers",
            "transfers_receiver_same_household",
            "receiver_id",
            "family_contributors",
        ),
        same_household(
            "family_support_receipts",
            "receipts_transfer_same_household",
            "transfer_id",
            "family_support_transfers",
        ),
        same_household(
            "family_support_receipts",
            "receipts_by_same_household",
            "received_by_id",
            "family_contributors",
        ),
    ]
