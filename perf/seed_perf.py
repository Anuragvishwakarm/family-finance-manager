"""Make a household with 50,000 entries (24 months) for the speed test."""
import random
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import Category
from apps.core.tenancy import household_context
from apps.households.services import create_household
from apps.ledger.models import Transaction

from django.conf import settings

assert settings.DEBUG, "Test data only: run this on a development copy, never production."
random.seed(42)
user = User.objects.filter(email="perf@example.com").first()
if not user:
    user = User.objects.create_user(email="perf@example.com", password="Perf-Test-Password-26",
                                    full_name="Perf Tester", is_email_verified=True,
                                    privacy_version="2026-12-18")
with transaction.atomic():
    hh = create_household(user=user, name="Perf Family")
with transaction.atomic(), household_context(hh.id, user_id=user.pk):
    exp = list(Category.objects.filter(kind="EXPENSE", parent__isnull=False))
    inc = list(Category.objects.filter(kind="INCOME", parent__isnull=True))
    today = date.today()
    rows = []
    for i in range(50_000):
        d = today - timedelta(days=random.randint(0, 730))
        if i % 25 == 0:
            c = random.choice(inc)
            rows.append(Transaction(household=hh, txn_date=d, flow_class="INCOME", direction=1,
                amount=Decimal(random.randint(5000, 90000)), category=c, created_by=user,
                description=f"Income {i}"))
        else:
            c = random.choice(exp)
            rows.append(Transaction(household=hh, txn_date=d, flow_class="EXPENSE", direction=-1,
                amount=Decimal(random.randint(20, 6000)) + Decimal("0.50"), category=c.parent,
                subcategory=c, nature=random.choice(["REGULAR", "EXTRA"]), created_by=user,
                description=f"Expense {i}"))
    Transaction.objects.bulk_create(rows, batch_size=2000)
    print(hh.id, Transaction.objects.count())
