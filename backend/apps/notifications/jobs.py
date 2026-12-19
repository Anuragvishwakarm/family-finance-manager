"""
The nightly job (Celery Beat, 00:30 India time). For every household, inside
that household's RLS context:

  1. make bills that are due within 35 days (bills.ensure_bills)
  2. top up repeating payments 35 days ahead (recurring.generate_all)
  3. remind: bills due soon / today, overdue bills, EMIs, repeating payments

Every step is safe to run twice: bills and upcoming items have unique keys, and
each reminder has a dedupe key (one per item per stage), so nothing doubles.
"""

import logging
from datetime import date

from django.utils import timezone

from apps.core.tenancy import household_context

logger = logging.getLogger("ffm.jobs")


def run_household(household_id, today: date | None = None) -> None:
    from zoneinfo import ZoneInfo

    from apps.bills import services as bills
    from apps.households.models import Household
    from apps.loans import services as loans
    from apps.recurring import services as recurring

    with household_context(household_id):
        household = Household.objects.select_related("settings").get(pk=household_id)
        today = today or timezone.now().astimezone(ZoneInfo(household.timezone)).date()
        from apps.subscriptions import entitlements

        entitlements.current(household)  # an ended paid plan moves to Free
        bills.ensure_bills(household, today)
        recurring.generate_all(household, today)
        bills.flag_due(household, today)
        bills.flag_overdue(household, today)
        loans.flag_due_emis(household, today)
        recurring.flag_due(household, today)


def run_all(today: date | None = None) -> dict:
    """Each household in its own transaction: one failure never stops the rest."""
    from django.db import transaction

    from apps.households.directory import active_households

    with transaction.atomic():
        households = active_households()
    done, failed = 0, 0
    for household_id, _tz in households:
        try:
            run_household(household_id, today)
            done += 1
        except Exception:  # noqa: BLE001 - logged, next household continues
            failed += 1
            logger.exception("Nightly job failed for household %s", household_id)
    from apps.privacy.services import purge_due

    erased = purge_due()  # households and accounts whose 30 days are over
    return {"households": done, "failed": failed, "erased": erased}
