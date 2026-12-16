from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .tenancy import clear_tenant_context, set_user_context


class TenantContextMixin:
    """
    Put this first in every API view's base classes.

    At the start of each request it wipes any old tenant setting, then (after
    the JWT is checked) records who the user is in app.user_id. Household views
    additionally set app.household_id once membership is confirmed
    (see apps.households.access.HouseholdAccess).
    """

    def initial(self, request, *args, **kwargs):
        clear_tenant_context()
        super().initial(request, *args, **kwargs)

    def perform_authentication(self, request):
        super().perform_authentication(request)
        user = request.user
        if user is not None and user.is_authenticated:
            set_user_context(user.pk)


class TenantAPIView(TenantContextMixin, APIView):
    pass


class HealthView(TenantAPIView):
    """Used by Docker and load balancers to check the API is alive."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses=inline_serializer("Health", {"status": serializers.CharField()}))
    def get(self, request):
        return Response({"status": "ok"})
