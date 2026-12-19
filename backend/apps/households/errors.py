"""Business-rule errors for households (HTTP 422 = "understood, but not allowed")."""

from rest_framework import status
from rest_framework.exceptions import APIException


class BusinessRuleError(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "business_rule"
    default_detail = "This action is not allowed."

    def __init__(self, message: str, code: str):
        super().__init__(detail=message, code=code)


def last_admin():
    return BusinessRuleError(
        "A household needs at least one Household Admin. Make someone else Admin first.",
        "last_admin",
    )


def member_limit(limit: int):
    return BusinessRuleError(
        f"The Free plan allows {limit} members, including pending invitations.",
        "member_limit_reached",
    )
