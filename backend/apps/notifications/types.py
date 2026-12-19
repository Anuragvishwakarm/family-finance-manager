"""
Every kind of reminder a person can switch on or off (design 2.15).

`email` is the default for a person who never changed their settings. The
email text never carries amounts unless the household allows it
(Settings -> Privacy), because emails get forwarded and read on shared phones.
Invitations and security emails are not listed: they cannot be turned off.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class NotificationType:
    code: str
    label: str
    description: str
    email: bool  # default for email
    email_text: str  # what the email says when amounts are hidden


TYPES = [
    NotificationType(
        "bill.due",
        "Bill due soon",
        "A few days before a bill is due, and on the day.",
        True,
        "A bill is due soon.",
    ),
    NotificationType(
        "bill.overdue", "Bill overdue", "A bill's due date has passed.", True, "A bill is overdue."
    ),
    NotificationType(
        "loan.emi_due",
        "EMI due",
        "A few days before an EMI is due, and on the day.",
        True,
        "An EMI is due soon.",
    ),
    NotificationType(
        "recurring.due",
        "Repeating payments",
        "A repeating payment (rent, maid, salary) is due to be confirmed.",
        False,
        "A repeating payment is waiting for you to confirm it.",
    ),
    NotificationType(
        "budget.threshold",
        "Budget alerts",
        "Spending reached 80% or 100% of a budget.",
        False,
        "A budget has reached an alert level.",
    ),
    NotificationType(
        "support.pending",
        "Family money on its way",
        "Money from family was sent and needs confirming.",
        False,
        "Family money is on its way. Please confirm when it arrives.",
    ),
    NotificationType(
        "export.ready",
        "Export ready",
        "A large report file has finished.",
        False,
        "Your report file is ready to download.",
    ),
]

BY_CODE = {t.code: t for t in TYPES}
