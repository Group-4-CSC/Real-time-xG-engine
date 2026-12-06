import math
import threading

from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from Analytics.xg_model import compute_xg
from config import mongo

MATCH_PROJECTION = {
    "_id": 0,
    "MatchID": 1,
    "MatchDate": 1,
    "HomeTeamName": 1,
    "AwayTeamName": 1,
}

SHOT_PROJECTION = {
    "_id": 0,
    "id": 1,
    "player": 1,
    "team": 1,
    "period": 1,
    "minute": 1,
    "x": 1,
    "y": 1,
    "outcome": 1,
    "body_part": 1,
    "xg": 1,
    "xg_status": 1,
    "statsbomb_xg": 1,
    "match_id": 1,
}

SERVER_SELECTION_TIMEOUT_MS = 5000

_client = None
_client_uri = None
_client_lock = threading.Lock()


class MatchDatabaseError(Exception):
    pass


def _mongo_uri():
    try:
        return mongo.configured_uri() or mongo.DEFAULT_LOCAL_URI
    except mongo.MongoConfigError as exc:
        raise MatchDatabaseError(str(exc)) from exc


def get_match_database():
    """Return the shared MongoClient and the configured database.

    MongoClient is thread-safe and pools connections, so one instance is
    reused for the life of the process and rebuilt only if the URI changes.
    """
    global _client, _client_uri
    uri = _mongo_uri()
    with _client_lock:
        if _client is None or uri != _client_uri:
            if _client is not None:
                _client.close()
            _client = MongoClient(
                uri, serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS
            )
            _client_uri = uri
        client = _client
    return client, client[settings.DATABASES["default"]["NAME"]]


def close_match_client():
    global _client, _client_uri
    with _client_lock:
        if _client is not None:
            _client.close()
        _client = None
        _client_uri = None


def _identifier(value):
    if value is None:
        return None
    return str(value)


def _identifier_variants(value):
    variants = [value]
    normalized = _identifier(value)
    if normalized not in (None, value):
        variants.append(normalized)
    if isinstance(normalized, str) and normalized.isdigit():
        number = int(normalized)
        if str(number) == normalized:
            variants.append(number)
    return list(dict.fromkeys(variants))


def _probability(value):
    """Return value as a float in [0, 1], or None. Zero is a valid value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not 0 <= value <= 1:
        return None
    return float(value)


def _xg_fields(shot):
    """Return (xg, xg_status) for a stored shot.

    Stored values win: a numeric ``xg`` is ``calculated`` and a stored
    ``unsupported`` status keeps ``xg`` null. Shots that were never scored
    are run through the same heuristic as the scoring script: ``calculated``
    with a number, ``unsupported`` when the model has no estimate, and
    ``pending`` only when the shot lacks valid coordinates or body part.
    ``statsbomb_xg`` is a separate reference and is never used here.
    """
    stored = _probability(shot.get("xg"))
    if stored is not None:
        return stored, "calculated"
    if shot.get("xg_status") == "unsupported":
        return None, "unsupported"

    try:
        estimate = compute_xg(
            {key: shot.get(key) for key in ("x", "y", "body_part")}
        )
    except (ValueError, TypeError):
        return None, "pending"
    estimate = _probability(estimate)
    if estimate is None:
        return None, "unsupported"
    return estimate, "calculated"


def _project_shot(shot, match_id):
    xg, xg_status = _xg_fields(shot)
    return {
        "id": _identifier(shot.get("id")),
        "player": shot.get("player"),
        "team": shot.get("team"),
        "period": shot.get("period"),
        "minute": shot.get("minute"),
        "x": shot.get("x"),
        "y": shot.get("y"),
        "outcome": shot.get("outcome"),
        "body_part": shot.get("body_part"),
        "xg": xg,
        "xg_status": xg_status,
        "statsbomb_xg": _probability(shot.get("statsbomb_xg")),
        "match_id": match_id,
    }


def _match_date(value):
    """Return the match date as YYYY-MM-DD, or None when it is missing or unreadable."""
    if value is None:
        return None
    if hasattr(value, "date") and callable(value.date):
        return value.date().isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    text = str(value).strip()[:10]
    return text if len(text) == 10 and text[4] == "-" and text[7] == "-" else None


def fetch_matches():
    try:
        _, database = get_match_database()
        match_documents = list(
            database["matchCollection"].find({}, MATCH_PROJECTION)
        )

        matches_by_id = {}
        query_ids = []
        for match in match_documents:
            match_id = _identifier(match.get("MatchID"))
            if match_id is None:
                continue
            matches_by_id[match_id] = {
                "match_id": match_id,
                "match_date": _match_date(match.get("MatchDate")),
                "teams": [
                    match.get("HomeTeamName"),
                    match.get("AwayTeamName"),
                ],
                "shots": [],
            }
            query_ids.extend(_identifier_variants(match["MatchID"]))

        if not query_ids:
            return []

        shots = database["shotCollection"].find(
            {"match_id": {"$in": list(dict.fromkeys(query_ids))}},
            SHOT_PROJECTION,
        )
        for shot in shots:
            match_id = _identifier(shot.get("match_id"))
            match = matches_by_id.get(match_id)
            if match is not None:
                match["shots"].append(_project_shot(shot, match_id))

        return list(matches_by_id.values())
    except PyMongoError as exc:
        raise MatchDatabaseError("Match data unavailable") from exc
