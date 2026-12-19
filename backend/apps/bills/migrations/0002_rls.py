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
    dependencies = [("bills", "0001_initial"), ("catalog", "0002_rls_and_defaults")]

    operations = [
        household_rls("bill_accounts"),
        household_rls("bills"),
        household_rls("bill_payments"),
        same_household(
            "bill_accounts", "bill_accounts_category_same_household", "category_id", "categories"
        ),
        same_household(
            "bill_accounts", "bill_accounts_sub_same_household", "subcategory_id", "categories"
        ),
        same_household(
            "bill_accounts",
            "bill_accounts_method_same_household",
            "payment_method_id",
            "payment_methods",
        ),
        same_household("bills", "bills_account_same_household", "account_id", "bill_accounts"),
        same_household("bill_payments", "bill_payments_bill_same_household", "bill_id", "bills"),
        same_household(
            "bill_payments",
            "bill_payments_method_same_household",
            "payment_method_id",
            "payment_methods",
        ),
    ]
