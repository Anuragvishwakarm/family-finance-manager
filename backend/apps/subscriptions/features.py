"""
Feature codes (design 12.2). `kind` is "limit" (a number; empty = unlimited) or
"switch" (on / off). FREE and PREMIUM are the starting values written by the
data migration; after that the Super Admin edits them in the console.
"""

FEATURES: list[dict] = [
    {"code": "members.max", "label": "Members", "kind": "limit", "unit": "members"},
    {
        "code": "households.max_per_user",
        "label": "Households you can create",
        "kind": "limit",
        "unit": "households",
    },
    {"code": "storage.max_mb", "label": "Receipt storage", "kind": "limit", "unit": "MB"},
    {"code": "exports.monthly", "label": "Exports a month", "kind": "limit", "unit": "files"},
    {"code": "accounts.max", "label": "Money accounts", "kind": "limit", "unit": "accounts"},
    {"code": "loans.max_active", "label": "Active loans", "kind": "limit", "unit": "loans"},
    {
        "code": "projects.max_active",
        "label": "Active home projects",
        "kind": "limit",
        "unit": "projects",
    },
    {
        "code": "recurring.max_rules",
        "label": "Repeating payments",
        "kind": "limit",
        "unit": "rules",
    },
    {"code": "notifications.email", "label": "Email reminders", "kind": "switch"},
    {"code": "notifications.sms_whatsapp", "label": "SMS / WhatsApp reminders", "kind": "switch"},
    {
        "code": "reports.advanced_analytics",
        "label": "Forecasts and insights",
        "kind": "switch",
    },
    {"code": "support.priority", "label": "Priority support", "kind": "switch"},
]
BY_CODE = {f["code"]: f for f in FEATURES}

# (enabled, limit)
FREE = {
    "members.max": (True, 5),
    "households.max_per_user": (True, 1),
    "storage.max_mb": (True, 500),
    "exports.monthly": (True, 20),
    "accounts.max": (True, 10),
    "loans.max_active": (True, 5),
    "projects.max_active": (True, 3),
    "recurring.max_rules": (True, 30),
    "notifications.email": (True, None),
    "notifications.sms_whatsapp": (False, None),
    "reports.advanced_analytics": (False, None),
    "support.priority": (False, None),
}
PREMIUM = {
    "members.max": (True, 15),
    "households.max_per_user": (True, 3),
    "storage.max_mb": (True, 10240),
    "exports.monthly": (True, None),
    "accounts.max": (True, None),
    "loans.max_active": (True, None),
    "projects.max_active": (True, None),
    "recurring.max_rules": (True, None),
    "notifications.email": (True, None),
    "notifications.sms_whatsapp": (True, None),
    "reports.advanced_analytics": (True, None),
    "support.priority": (True, None),
}
