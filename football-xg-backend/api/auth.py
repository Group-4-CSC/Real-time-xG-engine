"""Authentication serializers and endpoint helpers."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed

from .authentication import access_token_lifetime, issue_access_token


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()
        user_model = get_user_model()
        account = (
            user_model._default_manager.filter(email__iexact=email)
            .first()
        )
        user = None
        if account is not None:
            user = authenticate(
                request=self.context.get("request"),
                username=account.get_username(),
                password=attrs["password"],
            )

        if user is None or not user.is_active:
            raise AuthenticationFailed("Invalid email or password.")

        attrs["user"] = user
        return attrs


class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate_email(self, value):
        email = value.strip().lower()
        user_model = get_user_model()
        if (
            user_model._default_manager.filter(email__iexact=email).exists()
            or user_model._default_manager.filter(username=email).exists()
        ):
            raise serializers.ValidationError(
                "An account with that email already exists."
            )
        return email

    def validate(self, attrs):
        user_model = get_user_model()
        prospective_user = user_model(
            username=attrs["email"],
            email=attrs["email"],
        )
        try:
            validate_password(attrs["password"], prospective_user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"password": list(exc.messages)}
            ) from exc
        return attrs

    def create(self, validated_data):
        user_model = get_user_model()
        try:
            user_model._default_manager.create_user(
                username=validated_data["email"],
                email=validated_data["email"],
                password=validated_data["password"],
            )
            return user_model._default_manager.get(
                username=validated_data["email"]
            )
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"email": "An account with that email already exists."}
            ) from exc


def login_payload(validated):
    user = validated["user"]
    return {
        "token": issue_access_token(user),
        "expires_in": access_token_lifetime(),
        "user": {
            "email": user.email,
            "display_name": user.get_full_name() or user.get_username(),
        },
    }
