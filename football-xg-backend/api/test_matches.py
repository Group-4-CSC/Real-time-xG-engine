from unittest.mock import MagicMock, patch
from types import SimpleNamespace

from django.test import SimpleTestCase
from pymongo.errors import ServerSelectionTimeoutError
from rest_framework.test import APIClient

from Analytics.xg_model import compute_xg
from api.matches import (
    MatchDatabaseError,
    close_match_client,
    fetch_matches,
    get_match_database,
)
from config import mongo

MATCH = {"MatchID": 101, "HomeTeamName": "North", "AwayTeamName": "South"}
INSIDE_BOX = {"x": 90, "y": 50, "body_part": "right_foot"}
OUTSIDE_BOX = {"x": 40, "y": 50, "body_part": "right_foot"}


def shot(**overrides):
    base = {
        "id": "s1",
        "match_id": "101",
        "player": "Sam",
        "team": "North",
        "period": 1,
        "minute": 12,
        "outcome": "goal",
        **INSIDE_BOX,
    }
    base.update(overrides)
    return base


class MatchTestCase(SimpleTestCase):
    def setUp(self):
        close_match_client()
        self.addCleanup(close_match_client)

    def collections(self, matches, shots):
        match_collection = MagicMock()
        match_collection.find.return_value = iter(matches)
        shot_collection = MagicMock()
        shot_collection.find.return_value = iter(shots)
        database = MagicMock()
        database.__getitem__.side_effect = {
            "matchCollection": match_collection,
            "shotCollection": shot_collection,
        }.__getitem__
        return MagicMock(), database, match_collection, shot_collection

    def fetch(self, matches, shots):
        client, database, match_collection, shot_collection = self.collections(
            matches, shots
        )
        with patch(
            "api.matches.get_match_database",
            return_value=(client, database),
        ):
            return fetch_matches(), match_collection, shot_collection


class MongoConnectionTests(MatchTestCase):
    @patch("api.matches.MongoClient")
    def test_builds_atlas_uri_from_separate_environment_values(
        self, mock_mongo_client
    ):
        client = MagicMock()
        database = MagicMock()
        client.__getitem__.return_value = database
        mock_mongo_client.return_value = client

        with patch.dict(
            "os.environ",
            {
                "MONGODB_URI": "mongodb+srv://cluster_host/",
                "MONGO_HOST": "cluster0.example.mongodb.net",
                "MONGO_USERNAME": "database user",
                "MONGO_PASSWORD": "p@ss/word",
            },
            clear=True,
        ):
            returned_client, returned_database = get_match_database()

        self.assertIs(returned_client, client)
        self.assertIs(returned_database, database)
        mock_mongo_client.assert_called_once_with(
            "mongodb+srv://database+user:p%40ss%2Fword@"
            "cluster0.example.mongodb.net/?retryWrites=true&w=majority",
            serverSelectionTimeoutMS=5000,
        )

    @patch("api.matches.MongoClient")
    def test_full_mongodb_uri_takes_precedence(self, mock_mongo_client):
        with patch.dict(
            "os.environ",
            {
                "MONGODB_URI": "mongodb://localhost:27018/xg_database",
                "MONGO_USERNAME": "ignored",
                "MONGO_PASSWORD": "ignored",
            },
            clear=True,
        ):
            get_match_database()

        mock_mongo_client.assert_called_once_with(
            "mongodb://localhost:27018/xg_database",
            serverSelectionTimeoutMS=5000,
        )

    @patch("api.matches.MongoClient")
    def test_unconfigured_environment_uses_local_server(self, mock_mongo_client):
        with patch.dict("os.environ", {}, clear=True):
            get_match_database()

        mock_mongo_client.assert_called_once_with(
            mongo.DEFAULT_LOCAL_URI, serverSelectionTimeoutMS=5000
        )

    def test_incomplete_credentials_raise_domain_error(self):
        incomplete = [
            {"MONGO_HOST": "host.example", "MONGO_USERNAME": "user"},
            {"MONGO_USERNAME": "user", "MONGO_PASSWORD": "secret"},
        ]
        for env in incomplete:
            with self.subTest(env=sorted(env)):
                with patch.dict("os.environ", env, clear=True):
                    with self.assertRaises(MatchDatabaseError):
                        get_match_database()

    def test_django_and_pymongo_share_one_resolver(self):
        env = {
            "MONGO_HOST": "cluster0.example.mongodb.net",
            "MONGO_USERNAME": "user",
            "MONGO_PASSWORD": "pw",
            "MONGODB_DATABASE": "custom_db",
        }
        self.assertEqual(
            mongo.django_host(env), mongo.configured_uri(env)
        )
        self.assertEqual(mongo.database_name(env), "custom_db")
        self.assertEqual(mongo.database_name({}), "xg_database")
        self.assertEqual(mongo.django_host({}), mongo.DEFAULT_LOCAL_URI)

    @patch("api.matches.MongoClient")
    def test_client_is_reused_until_the_uri_changes(self, mock_mongo_client):
        mock_mongo_client.side_effect = lambda *a, **k: MagicMock()

        with patch.dict(
            "os.environ", {"MONGODB_URI": "mongodb://one"}, clear=True
        ):
            first, _ = get_match_database()
            second, _ = get_match_database()
            self.assertIs(first, second)
            self.assertEqual(mock_mongo_client.call_count, 1)

        with patch.dict(
            "os.environ", {"MONGODB_URI": "mongodb://two"}, clear=True
        ):
            third, _ = get_match_database()

        self.assertIsNot(third, first)
        self.assertEqual(mock_mongo_client.call_count, 2)
        first.close.assert_called_once_with()


class MatchesPayloadTests(MatchTestCase):
    def test_projects_and_groups_shots_for_multiple_matches(self):
        payload, matches, shots = self.fetch(
            [
                MATCH,
                {
                    "MatchID": "M2",
                    "MatchDate": "2017-06-03",
                    "HomeTeamName": "East",
                    "AwayTeamName": "West",
                },
            ],
            [
                shot(
                    id=7,
                    body_part="right_foot",
                    xg=0.4,
                    xg_status="calculated",
                    statsbomb_xg=0.31,
                    private="not returned",
                ),
                shot(
                    id="shot-2",
                    match_id="M2",
                    player="Alex",
                    team="West",
                    period=2,
                    minute=80,
                    outcome="saved",
                    **{**OUTSIDE_BOX, "body_part": "head"},
                ),
            ],
        )

        self.assertEqual(
            payload,
            [
                {
                    "match_id": "101",
                    "match_date": None,
                    "teams": ["North", "South"],
                    "shots": [
                        {
                            "id": "7",
                            "player": "Sam",
                            "team": "North",
                            "period": 1,
                            "minute": 12,
                            "x": 90,
                            "y": 50,
                            "outcome": "goal",
                            "body_part": "right_foot",
                            "xg": 0.4,
                            "xg_status": "calculated",
                            "statsbomb_xg": 0.31,
                            "match_id": "101",
                        }
                    ],
                },
                {
                    "match_id": "M2",
                    "match_date": "2017-06-03",
                    "teams": ["East", "West"],
                    "shots": [
                        {
                            "id": "shot-2",
                            "player": "Alex",
                            "team": "West",
                            "period": 2,
                            "minute": 80,
                            "x": 40,
                            "y": 50,
                            "outcome": "saved",
                            "body_part": "head",
                            "xg": None,
                            "xg_status": "unsupported",
                            "statsbomb_xg": None,
                            "match_id": "M2",
                        }
                    ],
                },
            ],
        )
        self.assertEqual(
            shots.find.call_args.args[0],
            {"match_id": {"$in": [101, "101", "M2"]}},
        )
        matches.find.assert_called_once()
        shots.find.assert_called_once()
        for collection in (matches, shots):
            collection.insert_one.assert_not_called()
            collection.update_one.assert_not_called()
            collection.delete_one.assert_not_called()

    def test_shots_without_a_matching_match_are_ignored(self):
        payload, _, _ = self.fetch(
            [{"MatchID": "12", "HomeTeamName": "Home", "AwayTeamName": "Away"}],
            [
                {"id": "orphan", "match_id": "missing"},
                {"id": "near", "match_id": "120"},
            ],
        )

        self.assertEqual(payload[0]["shots"], [])

    def shots_for(self, *shots):
        payload, _, _ = self.fetch([MATCH], list(shots))
        return payload[0]["shots"]

    def test_stored_numeric_xg_is_calculated_and_zero_is_kept(self):
        stored, zero = self.shots_for(
            shot(id="a", xg=0.42), shot(id="b", xg=0)
        )

        self.assertEqual((stored["xg"], stored["xg_status"]), (0.42, "calculated"))
        self.assertEqual((zero["xg"], zero["xg_status"]), (0.0, "calculated"))
        self.assertIsNotNone(zero["xg"])

    def test_stored_unsupported_status_keeps_xg_null(self):
        (result,) = self.shots_for(shot(xg=None, xg_status="unsupported"))

        self.assertEqual((result["xg"], result["xg_status"]), (None, "unsupported"))

    def test_unscored_shot_inside_the_box_is_calculated_by_the_model(self):
        (result,) = self.shots_for(shot(xg=None))

        self.assertEqual(result["xg_status"], "calculated")
        self.assertAlmostEqual(result["xg"], compute_xg(INSIDE_BOX))

    def test_unscored_shot_outside_the_model_is_unsupported_not_pending(self):
        (result,) = self.shots_for(shot(**OUTSIDE_BOX))

        self.assertEqual((result["xg"], result["xg_status"]), (None, "unsupported"))

    def test_shot_without_usable_inputs_is_pending(self):
        invalid = [
            shot(id="a", x=None),
            shot(id="b", body_part=None),
            shot(id="c", x=250),
        ]
        for result in self.shots_for(*invalid):
            with self.subTest(shot=result["id"]):
                self.assertEqual((result["xg"], result["xg_status"]), (None, "pending"))

    def test_statsbomb_reference_never_replaces_project_xg(self):
        supported, unsupported = self.shots_for(
            shot(id="a", statsbomb_xg=0.99),
            shot(id="b", statsbomb_xg=0.77, **OUTSIDE_BOX),
        )

        self.assertAlmostEqual(supported["xg"], compute_xg(INSIDE_BOX))
        self.assertNotEqual(supported["xg"], 0.99)
        self.assertEqual(supported["statsbomb_xg"], 0.99)
        self.assertIsNone(unsupported["xg"])
        self.assertEqual(unsupported["xg_status"], "unsupported")
        self.assertEqual(unsupported["statsbomb_xg"], 0.77)

    def test_out_of_range_stored_xg_is_not_trusted(self):
        (result,) = self.shots_for(shot(xg=7, **OUTSIDE_BOX))

        self.assertEqual((result["xg"], result["xg_status"]), (None, "unsupported"))


class MatchesFailureTests(MatchTestCase):
    @patch("api.matches.get_match_database")
    def test_database_client_failure_raises_domain_error(self, mock_database):
        mock_database.side_effect = ServerSelectionTimeoutError(
            "private timeout details"
        )

        with self.assertRaises(MatchDatabaseError) as error:
            fetch_matches()

        self.assertNotIn("private timeout details", str(error.exception))

    @patch(
        "api.views.fetch_matches",
        side_effect=MatchDatabaseError(
            "private connection and provider timeout details"
        ),
    )
    def test_database_failure_returns_safe_503(self, mock_fetch):
        client = APIClient()
        client.force_authenticate(
            user=SimpleNamespace(is_authenticated=True)
        )
        response = client.get("/api/matches/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"detail": "Match data is temporarily unavailable."},
        )
        response_body = response.content.decode()
        self.assertNotIn("private connection", response_body)
        self.assertNotIn("provider", response_body)
        mock_fetch.assert_called_once_with()


class MatchDateTests(SimpleTestCase):
    def test_match_date_is_normalized_or_left_empty(self):
        from datetime import datetime

        from api.matches import _match_date

        self.assertEqual(_match_date("2016-05-28"), "2016-05-28")
        self.assertEqual(_match_date("2016-05-28T00:00:00Z"), "2016-05-28")
        self.assertEqual(_match_date(datetime(2005, 5, 25, 19, 45)), "2005-05-25")
        self.assertIsNone(_match_date(None))
        self.assertIsNone(_match_date("May 2005"))
