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
    dependencies = [
        ("loans", "0001_initial"),
        ("catalog", "0002_rls_and_defaults"),
        ("households", "0005_people_id_household"),
    ]

    operations = [
        household_rls("loans"),
        household_rls("loan_installments"),
        household_rls("loan_payments"),
        household_rls("loan_rate_changes"),
        same_household(
            "loans", "loans_borrower_same_household", "borrower_person_id", "family_people"
        ),
        same_household(
            "loans", "loans_method_same_household", "payment_method_id", "payment_methods"
        ),
        same_household("loan_installments", "loan_inst_loan_same_household", "loan_id", "loans"),
        same_household("loan_payments", "loan_pay_loan_same_household", "loan_id", "loans"),
        same_household(
            "loan_payments", "loan_pay_inst_same_household", "installment_id", "loan_installments"
        ),
        same_household(
            "loan_payments",
            "loan_pay_method_same_household",
            "payment_method_id",
            "payment_methods",
        ),
        same_household("loan_rate_changes", "loan_rate_loan_same_household", "loan_id", "loans"),
    ]
