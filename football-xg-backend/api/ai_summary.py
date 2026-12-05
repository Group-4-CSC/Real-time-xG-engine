
"""AI match summary: only computed statistics enter the prompt."""

import json
import logging
import math
import os
import re
import socket
import uuid
from time import sleep
from urllib.parse import urlsplit

from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from rest_framework import serializers

logger = logging.getLogger(__name__)


class AIProviderError(RuntimeError):
    """Sanitized provider failure safe to expose through fallback handling."""

    def __init__(self, request_id, category):
        self.request_id = request_id
        self.category = category
        super().__init__("AI provider request failed.")


class TeamStatsSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    shots = serializers.IntegerField(min_value=0)
    goals = serializers.IntegerField(min_value=0)
    xg = serializers.FloatField(min_value=0, allow_null=True)
    xg_calculated_shots = serializers.IntegerField(min_value=0)
    xg_missing_shots = serializers.IntegerField(min_value=0)

    def validate_name(self, value):
        if re.search(r"[\x00-\x1f\x7f]", value):
            raise serializers.ValidationError(
                "Team names cannot contain control characters."
            )

        return value

    def validate(self, value):
        if value["goals"] > value["shots"]:
            raise serializers.ValidationError(
                "Goals cannot exceed shots."
            )

        if (
            value["xg_calculated_shots"]
            + value["xg_missing_shots"]
            != value["shots"]
        ):
            raise serializers.ValidationError(
                "xG coverage must add up to shots."
            )

        if (
            value["xg"] is None
            and value["xg_calculated_shots"] != 0
        ):
            raise serializers.ValidationError(
                "xG is required for calculated shots."
            )

        if (
            value["xg"] is not None
            and value["xg_calculated_shots"] == 0
        ):
            raise serializers.ValidationError(
                "No calculated shots: xG must be null."
            )

        if value["xg"] is not None and (
            not math.isfinite(value["xg"])
            or value["xg"] > value["xg_calculated_shots"]
        ):
            raise serializers.ValidationError(
                "xG must be finite and no larger than calculated shots."
            )

        return value


class SummaryInputSerializer(serializers.Serializer):
    match_id = serializers.CharField(max_length=100)
    half = serializers.ChoiceField(choices=["all", "1", "2"])
    teams = TeamStatsSerializer(many=True)

    def validate_teams(self, value):
        if len(value) != 2 or value[0]["name"] == value[1]["name"]:
            raise serializers.ValidationError(
                "Exactly two distinct teams are required."
            )

        return value


PROMPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "prompts"
    / "match_summary_v2.txt"
)


def load_system_prompt():
    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8")

        if not prompt.strip():
            raise RuntimeError(
                "AI prompt file is empty."
            )

        return prompt

    except (OSError, UnicodeError) as exc:
        raise RuntimeError(
            "AI prompt file is unavailable."
        ) from exc


def _provider_input(stats):
    """Replace user-controlled identifiers with fixed, semantic-free slots."""
    return {
        "half": stats["half"],
        "teams": [
            {
                "name": f"team_{chr(ord('a') + index)}",
                "shots": team["shots"],
                "goals": team["goals"],
                "xg": team["xg"],
                "xg_calculated_shots": team["xg_calculated_shots"],
                "xg_missing_shots": team["xg_missing_shots"],
            }
            for index, team in enumerate(stats["teams"])
        ],
    }


def _expected_assessment(stats):
    first, second = stats["teams"]
    if first["goals"] == second["goals"]:
        score_winner = "draw"
    else:
        score_winner = (
            "team_a" if first["goals"] > second["goals"] else "team_b"
        )

    if first["xg"] is None or second["xg"] is None:
        xg_leader = "insufficient"
    elif math.isclose(
        first["xg"],
        second["xg"],
        rel_tol=0,
        abs_tol=0.01 + 1e-12,
    ):
        xg_leader = "even"
    else:
        xg_leader = "team_a" if first["xg"] > second["xg"] else "team_b"

    coverage = (
        "partial"
        if any(team["xg_missing_shots"] > 0 for team in stats["teams"])
        else "complete"
    )
    return {
        "score_winner": score_winner,
        "xg_leader": xg_leader,
        "coverage": coverage,
    }


def _validate_provider_assessment(content, stats):
    try:
        assessment = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("AI assessment is not valid JSON.") from exc

    expected = _expected_assessment(stats)
    if assessment != expected:
        raise ValueError(
            "AI assessment does not match the validated match statistics."
        )

    return assessment


def _count_phrase(value, singular, plural=None):
    noun = singular if value == 1 else (plural or f"{singular}s")
    return f"{value} {noun}"


def _render_summary(stats, assessment):
    sentences = []
    names = {
        "team_a": stats["teams"][0]["name"],
        "team_b": stats["teams"][1]["name"],
    }

    for slot, team in zip(("team_a", "team_b"), stats["teams"]):
        name = names[slot]
        if team["xg"] is None:
            sentences.append(
                f"{name} scored "
                f"{_count_phrase(team['goals'], 'goal')} from "
                f"{_count_phrase(team['shots'], 'shot')}; its xG is unknown with "
                f"{_count_phrase(team['xg_calculated_shots'], 'supported shot')}."
            )
        else:
            sentences.append(
                f"{name} scored "
                f"{_count_phrase(team['goals'], 'goal')} from "
                f"{_count_phrase(team['shots'], 'shot')} and recorded "
                f"{team['xg']:.3f} "
                f"supported-shot xG from {team['xg_calculated_shots']} "
                f"of {_count_phrase(team['shots'], 'shot')}."
            )

    if assessment["score_winner"] == "draw":
        sentences.append("The score was drawn.")
    else:
        sentences.append(
            f"The score winner was {names[assessment['score_winner']]}."
        )

    if assessment["xg_leader"] == "even":
        sentences.append("Supported-shot xG was even.")
    elif assessment["xg_leader"] == "insufficient":
        sentences.append(
            "The supported-shot xG comparison is unavailable."
        )
    else:
        sentences.append(
            f"{names[assessment['xg_leader']]} had higher "
            "supported-shot xG."
        )

    if assessment["coverage"] == "partial":
        sentences.append(
            "xG coverage is partial; totals do not represent every shot."
        )
    else:
        sentences.append("xG coverage is complete.")

    return " ".join(sentences)


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
OPENAI_DEFAULT_BASE_URL = "https://api.openai.com/v1"
OPENAI_DEFAULT_MODEL = "gpt-4o-mini"
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_RETRYABLE_PROVIDER_STATUSES = {502, 503, 504}
_PROVIDER_RETRY_DELAY_SECONDS = 0.5


def _provider_settings():
    """Return ``(api_key, model, chat_url)`` for the selected provider.

    The provider is chosen explicitly with ``AI_PROVIDER`` (``gemini`` by
    default, or ``openai``). The credential, base URL and model always come
    from that provider's own variables, so a key is never sent to a
    different provider's endpoint:

    * ``gemini``: ``GEMINI_API_KEY`` and optional ``GEMINI_MODEL``; the
      endpoint is fixed to Google's OpenAI-compatible API.
    * ``openai``: ``OPENAI_API_KEY`` and optional ``OPENAI_MODEL`` and
      ``OPENAI_BASE_URL`` (any OpenAI-compatible HTTPS endpoint, or loopback
      HTTP for local testing).

    A missing key is returned as ``None`` so the caller falls back safely.
    An unknown provider or an unsafe URL raises ``RuntimeError``.
    """
    provider = (os.getenv("AI_PROVIDER") or "gemini").strip().lower()

    if provider == "gemini":
        return (
            (os.getenv("GEMINI_API_KEY") or "").strip() or None,
            (os.getenv("GEMINI_MODEL") or "").strip()
            or GEMINI_DEFAULT_MODEL,
            _chat_url(GEMINI_BASE_URL),
        )

    if provider == "openai":
        return (
            (os.getenv("OPENAI_API_KEY") or "").strip() or None,
            (os.getenv("OPENAI_MODEL") or "").strip()
            or OPENAI_DEFAULT_MODEL,
            _chat_url(
                (os.getenv("OPENAI_BASE_URL") or "").strip()
                or OPENAI_DEFAULT_BASE_URL
            ),
        )

    raise RuntimeError("AI provider is not supported.")


def _chat_url(base):
    parts = urlsplit(base.strip())
    host = (parts.hostname or "").lower()

    secure = parts.scheme == "https"
    local = parts.scheme == "http" and host in _LOOPBACK_HOSTS

    if (
        not (secure or local)
        or not host
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise RuntimeError("AI provider URL is not allowed.")

    return f"{base.strip().rstrip('/')}/chat/completions"


def _log_provider_failure(category, request_id, provider, model, status=None):
    """Log a non-sensitive failure category for production correlation."""
    del provider, model
    fields = f"category={category} request_id={request_id}"
    if status is not None:
        fields += f" status={status}"
    logger.warning("AI provider request failed: %s", fields)


def generate_summary(stats):
    request_id = uuid.uuid4().hex[:12]
    provider = (os.getenv("AI_PROVIDER") or "gemini").strip().lower()
    try:
        key, model, url = _provider_settings()
    except (RuntimeError, ValueError):
        _log_provider_failure(
            "invalid_config", request_id, provider, os.getenv(
                "GEMINI_MODEL" if provider == "gemini" else "OPENAI_MODEL"
            )
        )
        raise AIProviderError(request_id, "invalid_config") from None

    if not key:
        _log_provider_failure(
            "missing_config", request_id, provider, model
        )
        raise AIProviderError(request_id, "missing_config")

    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": load_system_prompt(),
            },
            {
                "role": "user",
                "content": json.dumps(
                    _provider_input(stats),
                    separators=(",", ":"),
                ),
            },
        ],
    }

    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    for attempt in range(2):
        try:
            with urlopen(request, timeout=15) as response:
                data = json.load(response)
            break

        except HTTPError as exc:
            if (
                exc.code in _RETRYABLE_PROVIDER_STATUSES
                and attempt == 0
            ):
                sleep(_PROVIDER_RETRY_DELAY_SECONDS)
                continue
            category = "rate_limit" if exc.code == 429 else "http_status"
            _log_provider_failure(
                category, request_id, provider, model, status=exc.code
            )
            raise AIProviderError(request_id, category) from None
        except URLError as exc:
            timed_out = isinstance(exc.reason, (TimeoutError, socket.timeout))
            category = "timeout" if timed_out else "transport"
            _log_provider_failure(
                category, request_id, provider, model
            )
            raise AIProviderError(request_id, category) from None
        except (TimeoutError, socket.timeout):
            _log_provider_failure("timeout", request_id, provider, model)
            raise AIProviderError(request_id, "timeout") from None
        except (OSError, UnicodeError):
            _log_provider_failure("transport", request_id, provider, model)
            raise AIProviderError(request_id, "transport") from None
        except json.JSONDecodeError:
            _log_provider_failure("malformed_json", request_id, provider, model)
            raise AIProviderError(request_id, "malformed_json") from None

    try:
        content = data["choices"][0]["message"]["content"]
        assessment = _validate_provider_assessment(content, stats)
        return _render_summary(stats, assessment)

    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        AttributeError,
    ):
        _log_provider_failure(
            "assessment_validation", request_id, provider, model
        )
        raise AIProviderError(
            request_id, "assessment_validation"
        ) from None


def generate_fallback_summary(stats):
    """Create a safe summary using only validated match statistics."""

    lines = []

    for team in stats["teams"]:
        name = team["name"]
        goals = team["goals"]
        shots = team["shots"]
        xg = team["xg"]
        missing = team["xg_missing_shots"]

        if xg is None:
            xg_text = "xG is unavailable"
        else:
            xg_text = f"xG is {xg:.2f}"

        if missing > 0:
            xg_text += " (incomplete xG data)"

        lines.append(
            f"{name}: {_count_phrase(goals, 'goal')}, "
            f"{_count_phrase(shots, 'shot')}, {xg_text}."
        )

    return (
        "AI analysis is unavailable. "
        "Here are the recorded match statistics: "
        + " ".join(lines)
    )
