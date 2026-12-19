"""
Optional modules that can be switched off for the whole installation.

Switching a module off only HIDES it: its tables, data and code stay, and
switching it back on brings everything back as it was. Hiding works through
permissions: nobody holds a hidden module's permissions, so its menu item,
form fields and API endpoints disappear (the API answers 403), while the
stored role switches are kept untouched for when it is switched on again.

Today there is one: money accounts (FEATURE_ACCOUNTS, off by default).
"""

from django.conf import settings

_PERMISSIONS = {"accounts": frozenset({"account.view", "account.manage"})}
_PLAN_FEATURES = {"accounts": frozenset({"accounts.max"})}
_SETTINGS = {"accounts": "FEATURE_ACCOUNTS"}


def enabled(module: str) -> bool:
    return bool(getattr(settings, _SETTINGS[module], False))


def hidden_permissions() -> frozenset[str]:
    return frozenset().union(*(p for m, p in _PERMISSIONS.items() if not enabled(m)))


def hidden_plan_features() -> frozenset[str]:
    return frozenset().union(*(f for m, f in _PLAN_FEATURES.items() if not enabled(m)))
