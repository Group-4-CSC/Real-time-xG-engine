import os
from urllib.parse import quote_plus

from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError


MATCH_PROJECTION = {
    "_id": 0,
    "MatchID": 1,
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
    "xg": 1,
    "match_id": 1,
}


class MatchDatabaseError(Exception):
    pass


def _mongo_uri():
    configured_uri = os.getenv("MONGODB_URI", "").strip()
    if configured_uri and "cluster_host" not in configured_uri:
        return configured_uri

    username = os.getenv("MONGO_USERNAME", "").strip()
    password = os.getenv("MONGO_PASSWORD", "")
    host = os.getenv("MONGO_HOST", "cluster0.lcou5nn.mongodb.net").strip()
    if not username or not password:
        raise MatchDatabaseError("MongoDB credentials are not configured")
    if not host:
        raise MatchDatabaseError("MongoDB host is not configured")

    return (
        f"mongodb+srv://{quote_plus(username)}:{quote_plus(password)}@{host}/"
        "?retryWrites=true&w=majority"
    )


def get_match_database():
    database_settings = settings.DATABASES["default"]
    client = MongoClient(_mongo_uri(), serverSelectionTimeoutMS=5000)
    return client, client[database_settings["NAME"]]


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


def _project_shot(shot, match_id):
    return {
        "id": _identifier(shot.get("id")),
        "player": shot.get("player"),
        "team": shot.get("team"),
        "period": shot.get("period"),
        "minute": shot.get("minute"),
        "x": shot.get("x"),
        "y": shot.get("y"),
        "outcome": shot.get("outcome"),
        "xg": shot.get("xg"),
        "match_id": match_id,
    }


def fetch_matches():
    client = None
    try:
        client, database = get_match_database()
        match_documents = database["matchCollection"].find(
            {}, MATCH_PROJECTION
        )
        match_documents = list(match_documents)

        matches_by_id = {}
        query_ids = []
        for match in match_documents:
            match_id = _identifier(match.get("MatchID"))
            if match_id is None:
                continue
            matches_by_id[match_id] = {
                "match_id": match_id,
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
    finally:
        if client is not None:
            client.close()
