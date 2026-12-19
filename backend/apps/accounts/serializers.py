from django.contrib.auth import password_validation
from rest_framework import serializers

from .models import User, normalize_email


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "is_email_verified",
            "is_platform_admin",
            "date_joined",
        ]
        read_only_fields = ["id", "email", "is_email_verified", "is_platform_admin", "date_joined"]


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    # DPDP Act 2023: clear, recorded agreement to the privacy notice.
    accept_privacy = serializers.BooleanField(write_only=True)

    def validate_accept_privacy(self, value):
        if value is not True:
            raise serializers.ValidationError(
                "Please read and accept the privacy notice to create an account.",
                code="consent_required",
            )
        return value

    def validate_email(self, value):
        email = normalize_email(value)
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError(
                "An account with this email already exists.", code="email_taken"
            )
        return email

    def validate(self, attrs):
        # Check the password against our rules, including "not similar to email".
        candidate = User(email=attrs["email"], full_name=attrs["full_name"])
        try:
            password_validation.validate_password(attrs["password"], user=candidate)
        except Exception as exc:  # django.core.exceptions.ValidationError
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data):
        from django.conf import settings
        from django.utils import timezone

        validated_data.pop("accept_privacy")
        return User.objects.create_user(
            **validated_data,
            privacy_accepted_at=timezone.now(),
            privacy_version=settings.PRIVACY_NOTICE_VERSION,
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField()


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Current password is wrong.", code="wrong_password")
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, user=self.context["request"].user)
        return value


class AccessTokenResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    user = UserSerializer()
