from zoneinfo import available_timezones

from rest_framework import serializers

from .models import Household, HouseholdMember


class HouseholdSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    my_permissions = serializers.SerializerMethodField()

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


class MemberSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    role = serializers.SerializerMethodField()

    class Meta:
        model = HouseholdMember
        fields = ["id", "full_name", "email", "role", "status", "joined_at"]

    def get_role(self, obj) -> dict:
        return {"code": obj.role.code, "name": obj.role.name}
