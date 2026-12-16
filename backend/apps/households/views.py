"""
Households API (design part 2.2 and 8.2):

    GET  /api/v1/households                      my households
    POST /api/v1/households                      create a household (verified users)
    GET  /api/v1/households/{household_id}       household details   (household.view)
    PATCH /api/v1/households/{household_id}      change settings     (household.manage)
    GET  /api/v1/households/{household_id}/members  member list     (member.view)
    GET  /api/v1/me/households                   same as the first one
"""

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.permissions import IsEmailVerified
from apps.core.views import TenantContextMixin

from .access import HouseholdScopedMixin
from .models import HouseholdMember
from .serializers import HouseholdCreateSerializer, HouseholdSerializer, MemberSerializer
from .services import create_household


def my_memberships(user) -> dict:
    """My ACTIVE memberships, keyed by household id."""
    members = HouseholdMember.objects.select_related("household", "role").filter(
        user_id=user.pk, status=HouseholdMember.Status.ACTIVE
    )
    return {m.household_id: m for m in members}


class HouseholdListCreateView(TenantContextMixin, generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = HouseholdSerializer
    pagination_class = None

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsEmailVerified()]
        return super().get_permissions()

    @extend_schema(responses={200: HouseholdSerializer(many=True)})
    def get(self, request):
        memberships = my_memberships(request.user)
        households = sorted((m.household for m in memberships.values()), key=lambda h: h.name)
        serializer = HouseholdSerializer(
            households, many=True, context={"memberships": memberships}
        )
        return Response(serializer.data)

    @extend_schema(request=HouseholdCreateSerializer, responses={201: HouseholdSerializer})
    def post(self, request):
        serializer = HouseholdCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        household = create_household(user=request.user, **serializer.validated_data)
        data = HouseholdSerializer(
            household, context={"memberships": my_memberships(request.user)}
        ).data
        return Response(data, status=status.HTTP_201_CREATED)


class HouseholdDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = HouseholdSerializer
    required_permissions = {"GET": "household.view", "PATCH": "household.manage"}
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        # HouseholdAccess already loaded it after checking membership.
        return self.request.household

    def get_serializer_context(self):
        context = super().get_serializer_context()
        membership = getattr(self.request, "membership", None)
        context["memberships"] = {membership.household_id: membership} if membership else {}
        return context


class MemberListView(HouseholdScopedMixin, generics.ListAPIView):
    serializer_class = MemberSerializer
    queryset = HouseholdMember.objects.select_related("user", "role").order_by("joined_at")
    required_permissions = {"GET": "member.view"}
