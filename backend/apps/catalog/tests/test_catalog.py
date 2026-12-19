"""Categories and payment methods (design 2.6 tests)."""

import pytest

from apps.catalog.defaults import EXPENSE_TREE, INCOME_LIST, PAYMENT_METHODS
from apps.catalog.models import Category
from apps.core.tenancy import household_context
from apps.households.services import add_member
from conftest import login

db = pytest.mark.django_db


def base(h):
    return f"/api/v1/households/{h.id}"


def find(rows, name, parent=None):
    return next(
        r
        for r in rows
        if r["name"] == name
        and (str(r["parent_id"]) if r["parent_id"] else None) == (str(parent) if parent else None)
    )


@db
def test_defaults_are_seeded_on_household_creation(api, alice, alice_household):
    login(api, alice)
    rows = api.get(f"{base(alice_household)}/categories").data
    parents = [r for r in rows if r["parent_id"] is None]
    expected_children = sum(len(c[4]) for c in EXPENSE_TREE)
    assert len(parents) == len(EXPENSE_TREE) + len(INCOME_LIST)
    assert len(rows) - len(parents) == expected_children
    groceries = find(rows, "Groceries")
    assert groceries["default_nature"] == "REGULAR"
    assert find(rows, "Food and dining")["default_nature"] == "EXTRA"
    assert find(rows, "Milk and dairy", groceries["id"])["kind"] == "EXPENSE"
    assert find(rows, "Loan interest")["is_system"] is True
    income = api.get(f"{base(alice_household)}/categories?kind=INCOME").data
    assert {r["name"] for r in income} == {name for name, _, _ in INCOME_LIST}
    methods = api.get(f"{base(alice_household)}/payment-methods").data
    assert [m["label"] for m in methods] == [label for _, label in PAYMENT_METHODS]


@db
def test_each_household_has_its_own_copy(api, alice, bob, alice_household, bob_household):
    login(api, alice)
    a_ids = {r["id"] for r in api.get(f"{base(alice_household)}/categories").data}
    login(api, bob)
    b_ids = {r["id"] for r in api.get(f"{base(bob_household)}/categories").data}
    assert a_ids and b_ids and not (a_ids & b_ids)


@db
def test_create_subcategory_and_reject_duplicates(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/categories"
    groceries = find(api.get(url).data, "Groceries")
    r = api.post(url, {"kind": "EXPENSE", "name": "Atta and rice", "parent_id": groceries["id"]})
    assert r.status_code == 201, r.data
    dup = api.post(url, {"kind": "EXPENSE", "name": "atta AND rice", "parent_id": groceries["id"]})
    assert dup.status_code == 400 and "name" in dup.data["error"]["fields"]
    # Same name under a different parent is fine.
    housing = find(api.get(url).data, "Housing")
    ok = api.post(url, {"kind": "EXPENSE", "name": "Atta and rice", "parent_id": housing["id"]})
    assert ok.status_code == 201


@db
def test_only_two_levels_and_same_kind(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/categories"
    rows = api.get(url).data
    sub = find(rows, "Milk and dairy", find(rows, "Groceries")["id"])
    third = api.post(url, {"kind": "EXPENSE", "name": "Ghee", "parent_id": sub["id"]})
    assert third.status_code == 400  # a subcategory cannot be a parent
    salary = find(rows, "Salary")
    wrong_kind = api.post(url, {"kind": "EXPENSE", "name": "Bonus", "parent_id": salary["id"]})
    assert wrong_kind.status_code == 400


@db
def test_cannot_use_another_households_category_as_parent(
    api, alice, bob, alice_household, bob_household
):
    login(api, bob)
    bob_parent = find(api.get(f"{base(bob_household)}/categories").data, "Groceries")
    login(api, alice)
    r = api.post(
        f"{base(alice_household)}/categories",
        {"kind": "EXPENSE", "name": "Sneaky", "parent_id": bob_parent["id"]},
    )
    assert r.status_code == 400


@db
def test_archive_hides_category_and_children_and_restore(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/categories"
    travel = find(api.get(url).data, "Travel")
    assert api.post(f"{url}/{travel['id']}/archive").status_code == 200
    visible = api.get(url).data
    assert all(r["id"] != travel["id"] and r["parent_id"] != travel["id"] for r in visible)
    everything = api.get(f"{url}?include_archived=true").data
    assert find(everything, "Travel")["is_archived"] is True
    assert api.post(f"{url}/{travel['id']}/restore").status_code == 200
    assert find(api.get(url).data, "Travel")["is_archived"] is False


@db
def test_system_category_cannot_be_archived(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/categories"
    interest = find(api.get(url).data, "Loan interest")
    r = api.post(f"{url}/{interest['id']}/archive")
    assert r.status_code == 422 and r.data["error"]["code"] == "system_category"


@db
def test_rename_but_not_move(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/categories"
    rows = api.get(url).data
    shopping = find(rows, "Shopping")
    r = api.patch(f"{url}/{shopping['id']}", {"name": "Shopping and clothes", "kind": "INCOME"})
    assert r.status_code == 200
    assert r.data["name"] == "Shopping and clothes" and r.data["kind"] == "EXPENSE"


@db
def test_member_can_read_but_not_manage(api, alice, bob, alice_household):
    add_member(household=alice_household, user=bob, role_code="member", added_by=alice)
    login(api, bob)
    url = f"{base(alice_household)}/categories"
    assert api.get(url).status_code == 200
    assert api.post(url, {"kind": "EXPENSE", "name": "Mine"}).status_code == 403
    assert (
        api.post(
            f"{base(alice_household)}/payment-methods", {"type": "UPI", "label": "X"}
        ).status_code
        == 403
    )


@db
def test_payment_methods_add_rename_turn_off(api, alice, alice_household):
    login(api, alice)
    url = f"{base(alice_household)}/payment-methods"
    r = api.post(url, {"type": "UPI", "label": "HDFC UPI"})
    assert r.status_code == 201
    assert api.post(url, {"type": "UPI", "label": "hdfc upi"}).status_code == 400
    off = api.patch(f"{url}/{r.data['id']}", {"is_active": False})
    assert off.status_code == 200
    assert all(m["id"] != r.data["id"] for m in api.get(url).data)
    assert any(m["id"] == r.data["id"] for m in api.get(f"{url}?include_inactive=true").data)


@db
def test_outsider_gets_404(api, bob, alice_household):
    login(api, bob)
    assert api.get(f"{base(alice_household)}/categories").status_code == 404


@db
def test_rls_hides_other_households_categories(alice_household, bob_household):
    with household_context(alice_household.id):
        ids = set(Category.objects.values_list("household_id", flat=True))
    assert ids == {alice_household.id}
