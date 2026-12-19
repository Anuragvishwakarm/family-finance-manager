from zoneinfo import available_timezones

from rest_framework import serializers

from apps.core.modules import hidden_permissions

from .catalog import ADMIN, ALL_CODES
from .models import FamilyPerson, Household, HouseholdMember, HouseholdSettings, Invitation, Role


class HouseholdSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    my_permissions = serializers.SerializerMethodField()
    my_member_id = serializers.SerializerMethodField()
    # Set only when a Super Admin is looking in with an approved support grant.
    support_until = serializers.SerializerMethodField()
    # When a deletion was asked for: the day everything is erased (else null).
    deletion_scheduled_for = serializers.SerializerMethodField()

    class Meta:
        model = Household
        fields = [
            "id",
            "name",
            "currency",
            "timezone",
            "fy_start_month",
            "personal_visibility",
            "status",
            "created_at",
            "my_role",
            "my_permissions",
            "my_member_id",
            "support_until",
            "deletion_scheduled_for",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def _membership(self, obj):
        memberships = self.context.get("memberships") or {}
        return memberships.get(obj.id)

    def get_my_role(self, obj) -> dict | None:
        member = self._membership(obj)
        return {"code": member.role.code, "name": member.role.name} if member else None

    def get_my_permissions(self, obj) -> list[str]:
        member = self._membership(obj)
        return sorted(member.permission_codes()) if member else []

    def get_my_member_id(self, obj) -> str | None:
        member = self._membership(obj)
        return str(member.id) if member and member.id else None

    def get_support_until(self, obj) -> str | None:
        member = self._membership(obj)
        grant = getattr(member, "grant", None)
        return grant.expires_at.isoformat() if grant else None

    def get_deletion_scheduled_for(self, obj) -> str | None:
        from apps.privacy.services import deletion_date

        when = deletion_date(obj.deletion_requested_at)
        return when.isoformat() if when else None

    def validate_timezone(self, value):
        if value not in available_timezones():
            raise serializers.ValidationError("Unknown time zone.")
        return value

    def validate_fy_start_month(self, value):
        if not 1 <= value <= 12:
            raise serializers.ValidationError("Must be a month number from 1 to 12.")
        return value

    def validate_currency(self, value):
        if value != "INR":
            raise serializers.ValidationError("Only INR is supported in this version.")
        return value


class HouseholdCreateSerializer(HouseholdSerializer):
    class Meta(HouseholdSerializer.Meta):
        extra_kwargs = {"name": {"required": True}}


class HouseholdSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = HouseholdSettings
        fields = ["budget_thresholds", "reminder_days_before", "email_amounts_enabled"]

    def validate_budget_thresholds(self, value):
        if not value or len(value) > 5 or any(not 1 <= v <= 200 for v in value):
            raise serializers.ValidationError("Give 1 to 5 percentages between 1 and 200.")
        return sorted(set(value))

    def validate_reminder_days_before(self, value):
        if not 0 <= value <= 30:
            raise serializers.ValidationError("Must be between 0 and 30 days.")
        return value


class RoleBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "code", "name"]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.ListField(
        child=serializers.ChoiceField(choices=ALL_CODES), required=False, write_only=True
    )
    member_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Role
        fields = ["id", "code", "name", "is_system", "permissions", "member_count"]
        read_only_fields = ["id", "code", "is_system"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        hidden = hidden_permissions()
        data["permissions"] = sorted(
            c
            for c in instance.role_permissions.values_list("permission__code", flat=True)
            if c not in hidden
        )
        data["editable"] = instance.code != ADMIN
        return data


class MemberSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    role = RoleBriefSerializer(read_only=True)

    class Meta:
        model = HouseholdMember
        fields = ["id", "user_id", "full_name", "email", "role", "status", "joined_at"]


class MemberDetailSerializer(MemberSerializer):
    overrides = serializers.SerializerMethodField()
    role_permissions = serializers.SerializerMethodField()
    effective_permissions = serializers.SerializerMethodField()

    class Meta(MemberSerializer.Meta):
        fields = [
            *MemberSerializer.Meta.fields,
            "overrides",
            "role_permissions",
            "effective_permissions",
        ]

    def get_overrides(self, obj) -> dict[str, bool]:
        hidden = hidden_permissions()
        return {
            o.permission.code: o.allowed
            for o in obj.permission_overrides.all()
            if o.permission.code not in hidden
        }

    def get_role_permissions(self, obj) -> list[str]:
        hidden = hidden_permissions()
        codes = obj.role.role_permissions.values_list("permission__code", flat=True)
        return sorted(c for c in codes if c not in hidden)

    def get_effective_permissions(self, obj) -> list[str]:
        return sorted(obj.permission_codes())


class MemberUpdateSerializer(serializers.Serializer):
    role_id = serializers.UUIDField()


class OverridesSerializer(serializers.Serializer):
    overrides = serializers.DictField(child=serializers.BooleanField())


class InvitationSerializer(serializers.ModelSerializer):
    role = RoleBriefSerializer(read_only=True)
    invited_by_name = serializers.CharField(source="invited_by.full_name", read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "status", "invited_by_name", "expires_at", "created_at"]

    def get_status(self, obj) -> str:
        from django.utils import timezone

        if obj.status == Invitation.Status.PENDING and obj.expires_at <= timezone.now():
            return Invitation.Status.EXPIRED
        return obj.status


class InvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role_id = serializers.UUIDField()


class InvitationPreviewSerializer(serializers.Serializer):
    household_name = serializers.CharField(source="household.name")
    invited_by_name = serializers.CharField(source="invited_by.full_name")
    role_name = serializers.CharField(source="role.name")
    email = serializers.EmailField()
    expires_at = serializers.DateTimeField()
    status = serializers.SerializerMethodField()

    def get_status(self, obj) -> str:
        return InvitationSerializer().get_status(obj)


class FamilyPersonSerializer(serializers.ModelSerializer):
    member_id = serializers.PrimaryKeyRelatedField(
        source="member", queryset=HouseholdMember.objects.all(), allow_null=True, required=False
    )
    member_name = serializers.CharField(source="member.user.full_name", read_only=True)

    class Meta:
        model = FamilyPerson
        fields = [
            "id",
            "name",
            "relationship",
            "city",
            "phone",
            "member_id",
            "member_name",
            "is_active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        household = getattr(request, "household", None)
        if household is not None:  # only members of THIS household can be linked
            self.fields["member_id"].queryset = HouseholdMember.objects.filter(
                household=household, status=HouseholdMember.Status.ACTIVE
            )

    def validate_name(self, value):
        value = value.strip()
        household = self.context["request"].household
        clash = FamilyPerson.objects.filter(household=household, name__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("Someone with this name is already in the list.")
        return value
