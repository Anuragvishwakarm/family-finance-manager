"""
One error format for the whole API (design part 8.1):

    {"error": {"code": "validation_error", "message": "...", "fields": {...}}}

The frontend can then show any error the same way.
"""

from rest_framework import exceptions, status
from rest_framework.views import exception_handler


def _first_code(codes):
    if isinstance(codes, str):
        return codes
    if isinstance(codes, list) and codes:
        return _first_code(codes[0])
    if isinstance(codes, dict) and codes:
        return _first_code(next(iter(codes.values())))
    return "error"


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        data = response.data
        fields = data if isinstance(data, dict) else {"non_field_errors": data}
        non_field = fields.get("non_field_errors") if isinstance(fields, dict) else None
        message = str(non_field[0]) if non_field else "Please correct the highlighted fields."
        error = {"code": "validation_error", "message": message, "fields": fields}
    else:
        detail = getattr(exc, "detail", None)
        code = _first_code(exc.get_codes()) if hasattr(exc, "get_codes") else "error"
        if isinstance(detail, dict):
            message = str(detail.get("detail", next(iter(detail.values()), "")))
            code = getattr(detail.get("detail"), "code", None) or detail.get("code") or code
        else:
            message = str(detail) if detail else str(exc)
        error = {"code": str(code), "message": message}

    if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS and "code" in error:
        error.setdefault("retry_after", response.headers.get("Retry-After"))
    response.data = {"error": error}
    return response
