"""Single source of MongoDB connection settings for Django and PyMongo."""

import os
from urllib.parse import quote_plus

DEFAULT_LOCAL_URI = "mongodb://127.0.0.1:27017"
DEFAULT_DATABASE = "xg_database"


class MongoConfigError(Exception):
    pass


def database_name(env=None):
    env = os.environ if env is None else env
    return env.get("MONGODB_DATABASE", "").strip() or DEFAULT_DATABASE


def configured_uri(env=None):
    """Return the configured MongoDB URI, or None when nothing is configured.

    A full ``MONGODB_URI`` wins. Otherwise the URI is built from
    ``MONGO_USERNAME``, ``MONGO_PASSWORD`` and ``MONGO_HOST`` with the
    credentials URL-encoded. A ``cluster_host`` placeholder URI is ignored.
    """
    env = os.environ if env is None else env
    uri = env.get("MONGODB_URI", "").strip()
    if uri and "cluster_host" not in uri:
        return uri

    username = env.get("MONGO_USERNAME", "").strip()
    password = env.get("MONGO_PASSWORD", "")
    host = env.get("MONGO_HOST", "").strip()
    if not (username or password or host):
        return None
    if not username or not password:
        raise MongoConfigError("MongoDB credentials are not configured")
    if not host:
        raise MongoConfigError("MongoDB host is not configured")

    return (
        f"mongodb+srv://{quote_plus(username)}:{quote_plus(password)}@{host}/"
        "?retryWrites=true&w=majority"
    )


def django_host(env=None):
    """URI for Django's DATABASES setting. Never raises at import time."""
    try:
        return configured_uri(env) or DEFAULT_LOCAL_URI
    except MongoConfigError:
        return DEFAULT_LOCAL_URI
