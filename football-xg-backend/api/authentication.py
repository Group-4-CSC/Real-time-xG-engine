"""Short-lived signed bearer tokens for the frontend."""

import os

from django.contrib.auth import get_user_model
from django.core import signing
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


TOKEN_SALT = "xg-insights-access"


def issue_access_token(user):
    signer = signing.TimestampSigner(salt=TOKEN_SALT)
    return signer.sign_object(
        {
            "user_id": str(user.pk),
            "username": user.get_username(),
        }
    )


def access_token_lifetime():
    return int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "28800"))


class SignedTokenAuthentication(BaseAuthentication):
    keyword = "Bearer"

    def authenticate_header(self, request):
        return self.keyword

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header:
            return None

        pieces = header.split()
        if len(pieces) != 2 or pieces[0].lower() != self.keyword.lower():
            raise AuthenticationFailed("Invalid Authorization header.")

        signer = signing.TimestampSigner(salt=TOKEN_SALT)
        try:
            payload = signer.unsign_object(
                pieces[1], max_age=access_token_lifetime()
            )
            user_id = payload["user_id"]
            username = payload["username"]
        except (
            signing.BadSignature,
            signing.SignatureExpired,
            KeyError,
            TypeError,
        ):
            raise AuthenticationFailed("Invalid or expired access token.") from None

        user = (
            get_user_model()
            ._default_manager.filter(pk=user_id, is_active=True)
            .first()
        )
        if (
            user is None
            or str(user.get_username()) != str(username)
        ):
            raise AuthenticationFailed("Invalid or expired access token.")

        return (user, pieces[1])
