"""
Row-Level Security for the ledger, plus "same household" foreign keys: a
transaction can only point at its own household's categories, payment
methods and family people (design 5.1).
"""

from django.db import migrations

from apps.core.rls import household_rls


def same_household_fk(name, column, table):
    return migrations.RunSQL(
        sql=(
            f"ALTER TABLE transactions ADD CONSTRAINT {name} FOREIGN KEY ({column}, household_id) "
            f"REFERENCES {table} (id, household_id)"
        ),
        reverse_sql=f"ALTER TABLE transactions DROP CONSTRAINT {name}",
    )


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0001_initial"),
        ("catalog", "0002_rls_and_defaults"),
        ("households", "0005_people_id_household"),
    ]

    operations = [
        household_rls("transactions"),
        same_household_fk("txn_category_same_household", "category_id", "categories"),
        same_household_fk("txn_subcategory_same_household", "subcategory_id", "categories"),
        same_household_fk("txn_method_same_household", "payment_method_id", "payment_methods"),
        same_household_fk("txn_person_same_household", "paid_by_person_id", "family_people"),
    ]
