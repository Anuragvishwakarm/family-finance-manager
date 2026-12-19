from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0005_account_link"),
        ("moneyaccounts", "0002_rls_permissions_plans"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "ALTER TABLE transactions ADD CONSTRAINT txn_account_same_household "
                "FOREIGN KEY (account_id, household_id) "
                "REFERENCES money_accounts (id, household_id)"
            ),
            reverse_sql="ALTER TABLE transactions DROP CONSTRAINT txn_account_same_household",
        )
    ]
