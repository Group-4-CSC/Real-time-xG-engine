"""Authentication serializers and endpoint helpers."""

from django.contrib.auth import authenticate, get_user_model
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
