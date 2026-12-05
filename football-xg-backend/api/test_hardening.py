import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

BACKEND = Path(__file__).resolve().parents[1]
STRONG_KEY = "k" * 50


class ThrottlingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_ai_endpoint_has_a_short_burst_limit(self):
        client = APIClient()
        client.force_authenticate(
            user=SimpleNamespace(is_authenticated=True, pk="user-1")
        )

        statuses = [
            client.post("/api/ai/match-summary/", {}, format="json").status_code
            for _ in range(7)
        ]

        self.assertEqual(statuses[:6], [400] * 6)
        self.assertEqual(statuses[6], 429)

    def test_throttled_response_tells_the_client_when_to_retry(self):
        client = APIClient()
        client.force_authenticate(
            user=SimpleNamespace(is_authenticated=True, pk="user-1")
        )
        for _ in range(6):
            client.post("/api/ai/match-summary/", {}, format="json")

        response = client.post("/api/ai/match-summary/", {}, format="json")

        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response.headers)

    def test_ordinary_endpoints_keep_the_higher_default_limit(self):
        client = APIClient()

        statuses = {client.get("/api/health/").status_code for _ in range(20)}

        self.assertEqual(statuses, {200})


def load_settings(**env):
    """Import config.settings in a clean process with exactly this env."""
    script = (
        "import json, config.settings as s;"
        "print(json.dumps({k: getattr(s, k, None) for k in "
        "['DEBUG','SECURE_SSL_REDIRECT','SESSION_COOKIE_SECURE',"
        "'CSRF_COOKIE_SECURE','SECURE_HSTS_SECONDS','SECURE_PROXY_SSL_HEADER',"
        "'ALLOWED_HOSTS','CORS_ALLOWED_ORIGINS','CSRF_TRUSTED_ORIGINS']}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env={"PATH": "", "SYSTEMROOT": "C:\\Windows", **env},
        capture_output=True,
        text=True,
    )
    return result


class ProductionSettingsTests(SimpleTestCase):
    GOOD = {
        "DJANGO_DEBUG": "False",
        "DJANGO_SECRET_KEY": STRONG_KEY,
        "DJANGO_ALLOWED_HOSTS": "api.example.com",
        "CORS_ALLOWED_ORIGINS": "https://app.example.com",
        "DJANGO_CSRF_TRUSTED_ORIGINS": "https://app.example.com",
    }

    def test_valid_production_environment_enables_https_protections(self):
        result = load_settings(**self.GOOD)

        self.assertEqual(result.returncode, 0, result.stderr[-400:])
        values = json.loads(result.stdout)
        self.assertIs(values["DEBUG"], False)
        self.assertIs(values["SECURE_SSL_REDIRECT"], True)
        self.assertIs(values["SESSION_COOKIE_SECURE"], True)
        self.assertIs(values["CSRF_COOKIE_SECURE"], True)
        self.assertGreater(values["SECURE_HSTS_SECONDS"], 0)
        self.assertEqual(
            values["SECURE_PROXY_SSL_HEADER"],
            ["HTTP_X_FORWARDED_PROTO", "https"],
        )
        self.assertEqual(values["ALLOWED_HOSTS"], ["api.example.com"])
        self.assertEqual(
            values["CORS_ALLOWED_ORIGINS"],
            [
                "https://app.example.com",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            ],
        )
        self.assertEqual(
            values["CSRF_TRUSTED_ORIGINS"], ["https://app.example.com"]
        )

    def test_production_allows_exact_loopback_development_origins(self):
        origins = (
            "http://localhost:5173,"
            "http://127.0.0.1:5173,"
            "https://group-4-csc.github.io"
        )
        result = load_settings(**{**self.GOOD, "CORS_ALLOWED_ORIGINS": origins})

        self.assertEqual(result.returncode, 0, result.stderr[-400:])
        values = json.loads(result.stdout)
        self.assertEqual(values["CORS_ALLOWED_ORIGINS"], origins.split(","))

    def test_production_rejects_unsafe_configuration(self):
        unsafe = {
            "missing secret key": {"DJANGO_SECRET_KEY": ""},
            "short secret key": {"DJANGO_SECRET_KEY": "short"},
            "wildcard host": {"DJANGO_ALLOWED_HOSTS": "*"},
            "http cors origin": {"CORS_ALLOWED_ORIGINS": "http://app.example.com"},
            "nonstandard loopback port": {
                "CORS_ALLOWED_ORIGINS": "http://localhost:8000"
            },
        }
        for name, override in unsafe.items():
            with self.subTest(name):
                result = load_settings(**{**self.GOOD, **override})

                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ImproperlyConfigured", result.stderr)

    def test_development_defaults_still_work_without_any_environment(self):
        result = load_settings()

        self.assertEqual(result.returncode, 0, result.stderr[-400:])
        values = json.loads(result.stdout)
        self.assertIs(values["DEBUG"], True)
        self.assertFalse(values["SECURE_SSL_REDIRECT"])
