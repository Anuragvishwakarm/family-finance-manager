"""
Idempotency-Key support for money-creating POSTs (design 8.1).

On a bad mobile network the app may send the same "Add expense" twice. If the
second request carries the same Idempotency-Key within 24 hours, we return the
first answer instead of saving a second copy.
"""

from django.core.cache import cache
from django.db import transaction
from rest_framework.response import Response

TTL_SECONDS = 24 * 60 * 60


def _key(request, value: str) -> str:
    household = getattr(request, "household", None)
    return f"idem:{getattr(household, 'id', '-')}:{request.user.pk}:{request.path}:{value[:100]}"


class IdempotentCreateMixin:
    def create(self, request, *args, **kwargs):
        value = request.headers.get("Idempotency-Key", "").strip()
        if not value:
            return super().create(request, *args, **kwargs)
        key = _key(request, value)
        cached = cache.get(key)
        if cached is not None:
            return Response(
                cached["data"], status=cached["status"], headers={"Idempotent-Replay": "true"}
            )
        response = super().create(request, *args, **kwargs)
        if 200 <= response.status_code < 300:
            payload = {"data": response.data, "status": response.status_code}
            # Only remember it once the row is really saved.
            transaction.on_commit(lambda: cache.set(key, payload, TTL_SECONDS))
        return response
