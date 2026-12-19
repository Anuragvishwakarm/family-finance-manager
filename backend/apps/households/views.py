"""
Households API (design part 2.2 and 8.2). `…` below means
/api/v1/households/{household_id}.

    GET  /households                  my households
    POST /households                  create a household (verified users)
    GET/PATCH …                       details / settings          household.view / .manage
    GET/PATCH …/settings              reminders, budget alerts     household.view / .manage
    POST …/leave                      leave the household          household.view
    GET  …/members                    member list                  member.view
    GET/PATCH/DELETE …/members/{id}   detail / change role / remove
    PUT  …/members/{id}/permissions   personal permission switches member.permissions
    GET/POST …/roles, PATCH …/roles/{id}                           member.view / .permissions
    GET/POST …/invitations; POST …/invitations/{id}/resend;
    DELETE …/invitations/{id}                                      member.invite
    GET/POST …/people, PATCH …/people/{id}                         household.view / people.manage
    GET  /permissions                 the list of permission switches
    GET  /invitations/{token}         invitation preview (anyone with the link)
    POST /invitations/{token}/accept  accept (logged in, verified, same email)
"""

from django.db import transaction
from django.db.models import Count, Q
from django.utils.text import slugify
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, status
from rest_framework import serializers as drf_serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.audit import services as audit
from apps.core.modules import hidden_permissions
from apps.core.permissions import IsEmailVerified
from apps.core.tasks import send_email
from apps.core.views import TenantAPIView, TenantContextMixin

from . import services
from .access import HouseholdScopedMixin
from .catalog import ADMIN, PERMISSIONS
from .emails import invitation_email
from .errors import BusinessRuleError
from .models import (
    FamilyPerson,
    HouseholdMember,
    HouseholdSettings,
    Invitation,
    Permission,
    Role,
    RolePermission,
)
from .serializers import (
    FamilyPersonSerializer,
    HouseholdCreateSerializer,
    HouseholdSerializer,
    HouseholdSettingsSerializer,
    InvitationCreateSerializer,
    InvitationPreviewSerializer,
    InvitationSerializer,
    MemberDetailSerializer,
    MemberSerializer,
    MemberUpdateSerializer,
    OverridesSerializer,
    RoleSerializer,
)

ACTIVE_MEMBERS = Q(members__status=HouseholdMember.Status.ACTIVE)


def my_memberships(user) -> dict:
    """My ACTIVE memberships, keyed by household id."""
    members = HouseholdMember.objects.select_related("household", "role").filter(
        user_id=user.pk, status=HouseholdMember.Status.ACTIVE
    )
    return {m.household_id: m for m in members}


# --- Households -------------------------------------------------------------------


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
        household = create_household(request, serializer.validated_data)
        data = HouseholdSerializer(
            household, context={"memberships": my_memberships(request.user)}
        ).data
        return Response(data, status=status.HTTP_201_CREATED)


def create_household(request, data):
    from apps.subscriptions import entitlements

    entitlements.check_new_household(request.user)
    return services.create_household(user=request.user, request=request, **data)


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

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "household.updated",
                request=self.request,
                entity=serializer.instance,
                changes=changes,
            )


class HouseholdSettingsView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = HouseholdSettingsSerializer
    required_permissions = {"GET": "household.view", "PATCH": "household.manage"}
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return HouseholdSettings.objects.get(household=self.request.household)

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "household.settings_updated",
                request=self.request,
                entity_type="household_settings",
                entity_id=str(self.request.household.id),
                changes=changes,
            )


class LeaveHouseholdView(HouseholdScopedMixin, TenantAPIView):
    required_permissions = {"POST": "household.view"}

    @extend_schema(request=None, responses={204: None})
    def post(self, request, household_id):
        services.remove_member(member=request.membership, request=request, action="member.left")
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Members ---------------------------------------------------------------------


class MemberListView(HouseholdScopedMixin, generics.ListAPIView):
    serializer_class = MemberSerializer
    queryset = HouseholdMember.objects.select_related("user", "role").order_by("joined_at")
    required_permissions = {"GET": "member.view"}

    def get_queryset(self):
        qs = super().get_queryset()
        wanted = self.request.query_params.get("status", HouseholdMember.Status.ACTIVE)
        return qs if wanted == "all" else qs.filter(status=wanted)


class MemberDetailView(HouseholdScopedMixin, generics.GenericAPIView):
    serializer_class = MemberDetailSerializer
    queryset = HouseholdMember.objects.select_related("user", "role")
    lookup_url_kwarg = "member_id"
    required_permissions = {
        "GET": "member.view",
        "PATCH": "member.permissions",
        "DELETE": "member.remove",
    }

    def get(self, request, household_id, member_id):
        return Response(MemberDetailSerializer(self.get_object()).data)

    @extend_schema(request=MemberUpdateSerializer, responses={200: MemberDetailSerializer})
    def patch(self, request, household_id, member_id):
        member = self.get_object()
        serializer = MemberUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = Role.objects.filter(
            household=request.household, id=serializer.validated_data["role_id"]
        ).first()
        if role is None:
            raise BusinessRuleError("That role does not exist in this household.", "invalid_role")
        services.change_role(member=member, role=role, request=request)
        return Response(MemberDetailSerializer(member).data)

    @extend_schema(responses={204: None})
    def delete(self, request, household_id, member_id):
        member = self.get_object()
        if member.status != HouseholdMember.Status.ACTIVE:
            raise NotFound()
        services.remove_member(member=member, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemberPermissionsView(HouseholdScopedMixin, generics.GenericAPIView):
    queryset = HouseholdMember.objects.select_related("user", "role")
    lookup_url_kwarg = "member_id"
    serializer_class = OverridesSerializer
    required_permissions = {"PUT": "member.permissions"}

    @extend_schema(request=OverridesSerializer, responses={200: MemberDetailSerializer})
    def put(self, request, household_id, member_id):
        member = self.get_object()
        serializer = OverridesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_permission_overrides(
            member=member, overrides=serializer.validated_data["overrides"], request=request
        )
        member = self.get_queryset().get(pk=member.pk)  # fresh, with new switches
        return Response(MemberDetailSerializer(member).data)


# --- Roles ---------------------------------------------------------------------------


class RoleListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = RoleSerializer
    pagination_class = None
    required_permissions = {"GET": "member.view", "POST": "member.permissions"}

    def get_queryset(self):
        return (
            Role.objects.filter(household=self.request.household)
            .annotate(member_count=Count("members", filter=ACTIVE_MEMBERS))
            .order_by("-is_system", "name")
        )

    def perform_create(self, serializer):
        household = self.request.household
        name = serializer.validated_data["name"].strip()
        code = slugify(name)[:40] or "role"
        if Role.objects.filter(household=household, code=code).exists():
            raise BusinessRuleError("A role with this name already exists.", "role_exists")
        role = Role.objects.create(
            household=household, code=code, name=name, created_by=self.request.user
        )
        _set_role_permissions(role, serializer.validated_data.get("permissions", []))
        serializer.instance = role
        audit.record(
            "role.created",
            request=self.request,
            entity=role,
            changes={"name": name, "permissions": serializer.validated_data.get("permissions", [])},
        )


class RoleDetailView(HouseholdScopedMixin, generics.GenericAPIView):
    serializer_class = RoleSerializer
    queryset = Role.objects.all()
    lookup_url_kwarg = "role_id"
    required_permissions = {"GET": "member.view", "PATCH": "member.permissions"}

    def get(self, request, household_id, role_id):
        return Response(RoleSerializer(self.get_object()).data)

    @extend_schema(request=RoleSerializer, responses={200: RoleSerializer})
    def patch(self, request, household_id, role_id):
        role = self.get_object()
        if role.code == ADMIN:
            raise BusinessRuleError(
                "The Household Admin role always has every permission.", "admin_role_locked"
            )
        serializer = RoleSerializer(role, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        changes = {}
        if "name" in serializer.validated_data and not role.is_system:
            changes["name"] = [role.name, serializer.validated_data["name"]]
            role.name = serializer.validated_data["name"].strip()
            role.save(update_fields=["name", "updated_at"])
        if "permissions" in serializer.validated_data:
            before = sorted(role.role_permissions.values_list("permission__code", flat=True))
            _set_role_permissions(role, serializer.validated_data["permissions"])
            changes["permissions"] = [before, sorted(serializer.validated_data["permissions"])]
        if changes:
            audit.record("role.updated", request=request, entity=role, changes=changes)
        return Response(RoleSerializer(role).data)


def _set_role_permissions(role: Role, codes: list[str]) -> None:
    # Switches of a hidden module are not shown on screen, so keep them as they are.
    hidden = hidden_permissions()
    kept = RolePermission.objects.filter(role=role, permission__code__in=hidden)
    kept_codes = list(kept.values_list("permission__code", flat=True))
    codes = [c for c in codes if c not in hidden] + kept_codes
    RolePermission.objects.filter(role=role).delete()
    permissions = Permission.objects.filter(code__in=set(codes))
    RolePermission.objects.bulk_create(RolePermission(role=role, permission=p) for p in permissions)


class PermissionCatalogView(TenantAPIView):
    """The list of switches, for building the permission screens."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses=inline_serializer(
            "PermissionItem",
            {
                "code": drf_serializers.CharField(),
                "module": drf_serializers.CharField(),
                "description": drf_serializers.CharField(),
            },
            many=True,
        )
    )
    def get(self, request):
        hidden = hidden_permissions()
        return Response(
            [
                {"code": c, "module": m, "description": d}
                for c, m, d in PERMISSIONS
                if c not in hidden
            ]
        )


# --- Invitations ----------------------------------------------------------------------


def _queue_invitation_email(invitation, token):
    subject, body = invitation_email(invitation, token)
    transaction.on_commit(lambda: send_email.delay(invitation.email, subject, body))


class InvitationListCreateView(HouseholdScopedMixin, generics.ListAPIView):
    serializer_class = InvitationSerializer
    pagination_class = None
    required_permissions = {"GET": "member.invite", "POST": "member.invite"}

    def get_queryset(self):
        return (
            Invitation.objects.filter(household=self.request.household)
            .exclude(status=Invitation.Status.ACCEPTED)
            .select_related("role", "invited_by")
            .order_by("-created_at")
        )

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data = {
            "results": response.data,
            "places_used": services.places_used(request.household.id),
            "member_limit": services.member_limit(request.household),
        }
        return response

    @extend_schema(request=InvitationCreateSerializer, responses={201: InvitationSerializer})
    def post(self, request, household_id):
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = Role.objects.filter(
            household=request.household, id=serializer.validated_data["role_id"]
        ).first()
        if role is None:
            raise BusinessRuleError("That role does not exist in this household.", "invalid_role")
        invitation, token = services.create_invitation(
            household=request.household,
            email=serializer.validated_data["email"],
            role=role,
            request=request,
        )
        _queue_invitation_email(invitation, token)
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


class InvitationDetailView(HouseholdScopedMixin, generics.GenericAPIView):
    queryset = Invitation.objects.select_related("role", "invited_by", "household")
    lookup_url_kwarg = "invitation_id"
    serializer_class = InvitationSerializer
    required_permissions = {"DELETE": "member.invite"}

    @extend_schema(responses={204: None})
    def delete(self, request, household_id, invitation_id):
        services.revoke_invitation(invitation=self.get_object(), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationResendView(HouseholdScopedMixin, generics.GenericAPIView):
    queryset = Invitation.objects.select_related("role", "invited_by", "household")
    lookup_url_kwarg = "invitation_id"
    serializer_class = InvitationSerializer
    required_permissions = {"POST": "member.invite"}

    @extend_schema(request=None, responses={200: InvitationSerializer})
    def post(self, request, household_id, invitation_id):
        invitation, token = services.resend_invitation(
            invitation=self.get_object(), request=request
        )
        _queue_invitation_email(invitation, token)
        return Response(InvitationSerializer(invitation).data)


class InvitationPreviewView(TenantAPIView):
    """Anyone holding the link can see who invited them, to which household."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation"

    @extend_schema(responses={200: InvitationPreviewSerializer})
    def get(self, request, token):
        invitation = services.find_invitation(token)
        if invitation is None:
            raise NotFound("This invitation link is not valid.", code="invitation_not_found")
        return Response(InvitationPreviewSerializer(invitation).data)


class InvitationAcceptView(TenantAPIView):
    permission_classes = [IsAuthenticated, IsEmailVerified]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invitation"

    @extend_schema(request=None, responses={200: HouseholdSerializer})
    def post(self, request, token):
        invitation = services.find_invitation(token)
        if invitation is None:
            raise NotFound("This invitation link is not valid.", code="invitation_not_found")
        services.accept_invitation(invitation=invitation, user=request.user, request=request)
        household = invitation.household
        data = HouseholdSerializer(
            household, context={"memberships": my_memberships(request.user)}
        ).data
        return Response(data)


# --- Family people --------------------------------------------------------------------


class FamilyPersonListCreateView(HouseholdScopedMixin, generics.ListCreateAPIView):
    serializer_class = FamilyPersonSerializer
    queryset = FamilyPerson.objects.select_related("member__user")
    pagination_class = None
    required_permissions = {"GET": "household.view", "POST": "people.manage"}

    def perform_create(self, serializer):
        person = serializer.save(household=self.request.household, created_by=self.request.user)
        audit.record(
            "person.created",
            request=self.request,
            entity=person,
            changes={"name": person.name, "relationship": person.relationship},
        )


class FamilyPersonDetailView(HouseholdScopedMixin, generics.RetrieveUpdateAPIView):
    serializer_class = FamilyPersonSerializer
    queryset = FamilyPerson.objects.select_related("member__user")
    lookup_url_kwarg = "person_id"
    http_method_names = ["get", "patch", "head", "options"]
    required_permissions = {"GET": "household.view", "PATCH": "people.manage"}

    def perform_update(self, serializer):
        changes = audit.diff(serializer.instance, serializer.validated_data)
        serializer.save()
        if changes:
            audit.record(
                "person.updated", request=self.request, entity=serializer.instance, changes=changes
            )
