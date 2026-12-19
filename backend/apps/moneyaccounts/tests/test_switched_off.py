"""FEATURE_ACCOUNTS=false hides money accounts everywhere but keeps every row."""

import pytest
from django.test import override_settings

from apps.households.models import HouseholdMember, Role
from apps.households.services import add_member
from apps.ledger.models import Transaction
from apps.moneyaccounts.models import MoneyAccount
from conftest import login, make_user

from .test_accounts import account, base, entry

db = pytest.mark.django_db


@db
def test_switched_off_hides_everything_and_keeps_data(api, alice, alice_household):
    h = alice_household
    login(api, alice)
    member = make_user("member@example.com")
    add_member(household=h, user=member, role_code="member")
    sbi = account(api, h, "SBI", opening="1000")
    txn = entry(api, h, "expenses", "50", sbi, "Groceries")
    m = HouseholdMember.objects.get(household=h, user=member)

    with override_settings(FEATURE_ACCOUNTS=False):
        me = api.get(base(h)).data
        assert not {"account.view", "account.manage"} & set(me["my_permissions"])
        assert api.get(f"{base(h)}/accounts").status_code == 403
        assert api.get(f"{base(h)}/accounts/summary").status_code == 403
        assert api.get(f"{base(h)}/account-transfers").status_code == 403
        codes = {p["code"] for p in api.get("/api/v1/permissions").data}
        assert "account.view" not in codes
        feats = {f["code"] for f in api.get(f"{base(h)}/subscription").data["features"]}
        assert "accounts.max" not in feats
        for plan in api.get("/api/v1/plans").data:
            assert "accounts.max" not in {f["code"] for f in plan["features"]}

        # Editing an entry (even sending an account) leaves the stored link alone.
        r = api.patch(
            f"{base(h)}/expenses/{txn['id']}",
            {"amount": "60", "account_id": None, "version": txn["version"]},
            format="json",
        )
        assert r.status_code == 200, r.data
        assert str(Transaction.objects.get(pk=txn["id"]).account_id) == sbi["id"]

        # Saving a role or a member's switches keeps the hidden account switches.
        role = Role.objects.get(household=h, code="member")
        r = api.get(f"{base(h)}/roles/{role.id}").data
        assert "account.view" not in r["permissions"]
        r = api.patch(
            f"{base(h)}/roles/{role.id}", {"permissions": r["permissions"]}, format="json"
        )
        assert r.status_code == 200, r.data
        r = api.put(
            f"{base(h)}/members/{m.id}/permissions",
            {"overrides": {"report.view": False}},
            format="json",
        )
        assert r.status_code == 200, r.data

    assert MoneyAccount.objects.filter(household=h).count() == 1
    assert "account.view" in set(role.role_permissions.values_list("permission__code", flat=True))
    # Switched back on: everything is as it was.
    assert api.get(f"{base(h)}/accounts").status_code == 200
    login(api, member)
    assert "account.view" in api.get(base(h)).data["my_permissions"]
