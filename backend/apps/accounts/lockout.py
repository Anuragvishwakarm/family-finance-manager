"""
Login lockout (design part 2.1): 5 failed logins in 15 minutes locks login for
that email + IP address for 15 minutes. Counters live in Redis (the cache).
"""

import hashlib

from django.conf import settings
from django.core.cache import cache


def _key(email: str, ip: str) -> str:
    digest = hashlib.sha256(f"{email}|{ip}".encode()).hexdigest()
    return f"login-failures:{digest}"


def is_locked(email: str, ip: str) -> bool:
    return cache.get(_key(email, ip), 0) >= settings.LOGIN_LOCKOUT_MAX_FAILURES


def record_failure(email: str, ip: str) -> None:
    key = _key(email, ip)
    window = settings.LOGIN_LOCKOUT_WINDOW_SECONDS
    if cache.add(key, 1, timeout=window):
        return
    try:
        cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.set(key, 1, timeout=window)


def reset(email: str, ip: str) -> None:
    cache.delete(_key(email, ip))
