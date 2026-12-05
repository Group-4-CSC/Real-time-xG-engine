from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core import signing
from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient, APIRequestFactory

from api.authentication import (
    SignedTokenAuthentication,
    TOKEN_SALT,
    issue_access_token,
)


class AuthEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()

    @patch("api.auth.get_user_model")
    def test_unregistered_email_is_rejected(self, get_user_model):
        get_user_model.return_value._default_manager.filter.return_value.first.return_value = None

        response = self.client.post(
            "/api/auth/login/",
            {"email": "fake@example.com", "password": "anything"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(), {"detail": "Invalid email or password."}
        )

    @patch("api.auth.authenticate")
    @patch("api.auth.get_user_model")
    def test_wrong_password_is_rejected(
        self, get_user_model, mock_authenticate
    ):
        user = SimpleNamespace(
            pk="user-1",
            email="coach@example.com",
            username="coach@example.com",
            is_active=True,
            get_username=lambda: "coach@example.com",
        )
        get_user_model.return_value._default_manager.filter.return_value.first.return_value = user
        mock_authenticate.return_value = None

        response = self.client.post(
            "/api/auth/login/",
            {"email": "coach@example.com", "password": "wrong"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(), {"detail": "Invalid email or password."}
        )

    @patch("api.auth.authenticate")
    @patch("api.auth.get_user_model")
    def test_registered_account_gets_short_lived_signed_token(
        self, get_user_model, mock_authenticate
    ):
        user = SimpleNamespace(
            pk="user-1",
            email="coach@example.com",
            username="coach@example.com",
            is_active=True,
            get_username=lambda: "coach@example.com",
            get_full_name=lambda: "Coach One",
        )
        get_user_model.return_value._default_manager.filter.return_value.first.return_value = user
        mock_authenticate.return_value = user

        response = self.client.post(
            "/api/auth/login/",
            {"email": "COACH@example.com", "password": "correct horse"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], user.email)
        self.assertGreater(response.json()["expires_in"], 0)
        payload = signing.TimestampSigner(
            salt=TOKEN_SALT
        ).unsign_object(response.json()["token"])
        self.assertEqual(payload["user_id"], "user-1")
        self.assertEqual(payload["username"], "coach@example.com")

    def test_login_validation_rejects_malformed_email(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": "not-an-email", "password": "anything"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json())

    def test_login_is_rate_limited_after_ten_attempts(self):
        with patch("api.auth.get_user_model") as get_user_model:
            get_user_model.return_value._default_manager.filter.return_value.first.return_value = None
            statuses = [
                self.client.post(
                    "/api/auth/login/",
                    {"email": f"fake{i}@example.com", "password": "wrong"},
                    format="json",
                ).status_code
                for i in range(11)
            ]

        self.assertEqual(statuses[:10], [401] * 10)
        self.assertEqual(statuses[10], 429)


class SignedTokenAuthenticationTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @patch("api.authentication.get_user_model")
    def test_valid_token_returns_active_user(self, get_user_model):
        user = SimpleNamespace(
            pk="user-1",
            is_active=True,
            is_authenticated=True,
            get_username=lambda: "coach@example.com",
        )
        get_user_model.return_value._default_manager.filter.return_value.first.return_value = user
        token = issue_access_token(user)
        request = self.factory.get(
            "/api/matches/",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        authenticated, returned_token = (
            SignedTokenAuthentication().authenticate(request)
        )

        self.assertIs(authenticated, user)
        self.assertEqual(returned_token, token)

    def test_bad_token_is_rejected(self):
        request = self.factory.get(
            "/api/matches/",
            HTTP_AUTHORIZATION="Bearer not-a-signed-token",
        )

        with self.assertRaises(AuthenticationFailed):
            SignedTokenAuthentication().authenticate(request)

    @patch("api.authentication.get_user_model")
    def test_inactive_or_missing_user_is_rejected(self, get_user_model):
        user = SimpleNamespace(
            pk="user-1",
            get_username=lambda: "coach@example.com",
        )
        token = issue_access_token(user)
        get_user_model.return_value._default_manager.filter.return_value.first.return_value = None
        request = self.factory.get(
            "/api/matches/",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )

        with self.assertRaises(AuthenticationFailed):
            SignedTokenAuthentication().authenticate(request)

    def test_protected_live_endpoints_require_authentication(self):
        client = APIClient()

        matches = client.get("/api/matches/")
        summary = client.post("/api/ai/match-summary/", {}, format="json")

        self.assertEqual(matches.status_code, 401)
        self.assertEqual(summary.status_code, 401)
        self.assertEqual(
            matches.headers["WWW-Authenticate"],
            "Bearer",
        )
