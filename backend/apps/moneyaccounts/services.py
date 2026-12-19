"""
Balances and transfers. A balance is always worked out from the rows, never
stored, so it can't drift:

    balance = opening balance
              + every non-void ledger entry on the account (income +, spending −)
              + transfers in − transfers out
    (only rows dated on/after the opening date and up to the chosen day)

Credit cards are shown the other way round: what you OWE. Spending on the
card raises the due, paying the card bill (a transfer into it) lowers it.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.households.errors import BusinessRuleError
from apps.ledger.models import Transaction

from .models import AccountTransfer, MoneyAccount

ZERO = Decimal("0.00")


def _ledger(account_ids, upto: date):
    return Transaction.objects.filter(account_id__in=account_ids, is_void=False, txn_date__lte=upto)


def _transfers(household, upto: date):
    return AccountTransfer.objects.filter(
        household=household, is_void=False, transfer_date__lte=upto
    )


def balances(household, accounts, upto: date) -> dict:
    """Money in each account on `upto` (for cards: the signed balance, negative = owed)."""
    accounts = list(accounts)
    if not accounts:
        return {}
    ids = [a.id for a in accounts]
    opening = {a.id: a.opening_date for a in accounts}
    result = {a.id: (-a.opening_balance if a.is_card else a.opening_balance) for a in accounts}
    rows = (
        _ledger(ids, upto)
        .values("account_id", "txn_date", "direction")
        .annotate(total=Sum("amount"))
    )
    for r in rows:
        if r["txn_date"] >= opening[r["account_id"]]:
            result[r["account_id"]] += r["direction"] * r["total"]
    moves = (
        _transfers(household, upto)
        .filter(Q(from_account_id__in=ids) | Q(to_account_id__in=ids))
        .values("from_account_id", "to_account_id", "transfer_date", "amount")
    )
    for t in moves:
        if t["from_account_id"] in result and t["transfer_date"] >= opening[t["from_account_id"]]:
            result[t["from_account_id"]] -= t["amount"]
        if t["to_account_id"] in result and t["transfer_date"] >= opening[t["to_account_id"]]:
            result[t["to_account_id"]] += t["amount"]
    return {k: v.quantize(ZERO) for k, v in result.items()}


def display(account: MoneyAccount, signed: Decimal) -> dict:
    """What the screen shows: cards as 'due', others as 'balance'."""
    if account.is_card:
        due = -signed
        available = account.credit_limit - due if account.credit_limit else None
        return {"balance": signed, "due": due, "available_credit": available}
    return {"balance": signed, "due": None, "available_credit": None}


def summary(household, upto: date) -> dict:
    accounts = list(MoneyAccount.objects.filter(household=household, is_archived=False))
    bal = balances(household, accounts, upto)
    have = sum((bal[a.id] for a in accounts if not a.is_card and a.include_in_total), ZERO)
    owe = sum((-bal[a.id] for a in accounts if a.is_card and a.include_in_total), ZERO)
    by_kind: dict[str, Decimal] = {}
    for a in accounts:
        if a.include_in_total and not a.is_card:
            by_kind[a.kind] = by_kind.get(a.kind, ZERO) + bal[a.id]
    return {
        "as_of": upto,
        "money_you_have": have,
        "card_dues": owe,
        "net": have - owe,
        "by_kind": [
            {"kind": k, "label": MoneyAccount.Kind(k).label, "balance": v}
            for k, v in sorted(by_kind.items())
        ],
        "accounts": len(accounts),
    }


def statement(account: MoneyAccount, start: date, end: date) -> dict:
    """Every movement in [start, end] with a running balance, newest first."""
    start = max(start, account.opening_date)
    before = start.fromordinal(start.toordinal() - 1)
    opening = (
        balances(account.household, [account], before)[account.id]
        if before >= account.opening_date
        else (-account.opening_balance if account.is_card else account.opening_balance)
    )
    items = []
    for t in (
        _ledger([account.id], end)
        .filter(txn_date__gte=start)
        .select_related("category", "created_by")
    ):
        items.append(
            {
                "kind": "entry",
                "id": t.id,
                "date": t.txn_date,
                "created_at": t.created_at,
                "description": t.description or (t.category.name if t.category else ""),
                "flow_class": t.flow_class,
                "category": t.category.name if t.category else None,
                "amount": t.direction * t.amount,
                "source_type": t.source_type,
            }
        )
    for t in (
        _transfers(account.household, end)
        .filter(transfer_date__gte=start)
        .filter(Q(from_account=account) | Q(to_account=account))
        .select_related("from_account", "to_account")
    ):
        out = t.from_account_id == account.id
        other = t.to_account if out else t.from_account
        items.append(
            {
                "kind": "transfer",
                "id": t.id,
                "date": t.transfer_date,
                "created_at": t.created_at,
                "description": t.note or (f"To {other.name}" if out else f"From {other.name}"),
                "flow_class": "TRANSFER",
                "category": None,
                "amount": -t.amount if out else t.amount,
                "source_type": "TRANSFER",
            }
        )
    items.sort(key=lambda i: (i["date"], i["created_at"]))
    running = opening
    for i in items:
        running += i["amount"]
        i["balance_after"] = running
    items.reverse()
    money_in = sum((i["amount"] for i in items if i["amount"] > 0), ZERO)
    money_out = -sum((i["amount"] for i in items if i["amount"] < 0), ZERO)
    return {
        "from": start,
        "to": end,
        "opening": opening,
        "money_in": money_in,
        "money_out": money_out,
        "closing": running,
        "items": items,
    }


def has_activity(account: MoneyAccount) -> bool:
    return (
        Transaction.objects.filter(account=account).exists()
        or AccountTransfer.objects.filter(Q(from_account=account) | Q(to_account=account)).exists()
    )


def create_transfer(*, request, data: dict) -> AccountTransfer:
    src, dst = data["from_account"], data["to_account"]
    if src.id == dst.id:
        raise BusinessRuleError("Choose two different accounts.", "same_account")
    for a in (src, dst):
        if a.is_archived:
            raise BusinessRuleError(f"{a.name} is archived.", "account_archived")
    t = AccountTransfer.objects.create(household=request.household, created_by=request.user, **data)
    audit.record(
        "account.transfer_created",
        request=request,
        entity=t,
        entity_type="account_transfer",
        changes={"from": src.name, "to": dst.name, "amount": str(t.amount)},
    )
    return t


def void_transfer(*, request, transfer: AccountTransfer) -> AccountTransfer:
    if transfer.is_void:
        raise BusinessRuleError("This transfer was already undone.", "voided")
    transfer.is_void = True
    transfer.voided_at = timezone.now()
    transfer.save(update_fields=["is_void", "voided_at", "updated_at"])
    audit.record(
        "account.transfer_voided",
        request=request,
        entity=transfer,
        entity_type="account_transfer",
        changes={"amount": str(transfer.amount)},
    )
    return transfer
