from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from pymongo.errors import ServerSelectionTimeoutError
from rest_framework.test import APIClient

from api.matches import MatchDatabaseError, fetch_matches, get_match_database


class MatchesEndpointTests(SimpleTestCase):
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
        client = MagicMock()
        return client, database, match_collection, shot_collection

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
        client = MagicMock()
        mock_mongo_client.return_value = client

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

    def test_missing_atlas_credentials_raise_domain_error(self):
        with patch.dict(
            "os.environ",
            {"MONGODB_URI": "mongodb+srv://cluster_host/"},
            clear=True,
        ):
            with self.assertRaises(MatchDatabaseError):
                get_match_database()

    def test_projects_and_groups_shots_for_multiple_matches(self):
        client, database, matches, shots = self.collections(
            [
                {
                    "MatchID": 101,
                    "HomeTeamName": "North",
                    "AwayTeamName": "South",
                },
                {
                    "MatchID": "M2",
                    "HomeTeamName": "East",
                    "AwayTeamName": "West",
                },
            ],
            [
                {
                    "id": 7,
                    "match_id": "101",
                    "player": "Sam",
                    "team": "North",
                    "period": 1,
                    "minute": 12,
                    "x": 90,
                    "y": 45,
                    "outcome": "goal",
                    "xg": 0.4,
                    "private": "not returned",
                },
                {
                    "id": "shot-2",
                    "match_id": "M2",
                    "player": "Alex",
                    "team": "West",
                    "minute": 80,
                    "x": 84,
                    "y": 52,
                    "outcome": "saved",
                },
            ],
        )

        with patch(
            "api.matches.get_match_database",
            return_value=(client, database),
        ):
            payload = fetch_matches()

        self.assertEqual(
            payload,
            [
                {
                    "match_id": "101",
                    "teams": ["North", "South"],
                    "shots": [
                        {
                            "id": "7",
                            "player": "Sam",
                            "team": "North",
                            "period": 1,
                            "minute": 12,
                            "x": 90,
                            "y": 45,
                            "outcome": "goal",
                            "xg": 0.4,
                            "match_id": "101",
                        }
                    ],
                },
                {
                    "match_id": "M2",
                    "teams": ["East", "West"],
                    "shots": [
                        {
                            "id": "shot-2",
                            "player": "Alex",
                            "team": "West",
                            "period": None,
                            "minute": 80,
                            "x": 84,
                            "y": 52,
                            "outcome": "saved",
                            "xg": None,
                            "match_id": "M2",
                        }
                    ],
                },
            ],
        )
        matches.find.assert_called_once()
        shots.find.assert_called_once()
        self.assertEqual(
            matches.find.call_args.args,
            (
                {},
                {
                    "_id": 0,
                    "MatchID": 1,
                    "HomeTeamName": 1,
                    "AwayTeamName": 1,
                },
            ),
        )
        self.assertEqual(
            shots.find.call_args.args,
            (
                {"match_id": {"$in": [101, "101", "M2"]}},
                {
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
                },
            ),
        )
        client.close.assert_called_once_with()
        matches.insert_one.assert_not_called()
        matches.update_one.assert_not_called()
        matches.delete_one.assert_not_called()
        shots.insert_one.assert_not_called()
        shots.update_one.assert_not_called()
        shots.delete_one.assert_not_called()

    def test_shots_without_a_matching_match_are_ignored(self):
        client, database, _, _ = self.collections(
            [
                {
                    "MatchID": "12",
                    "HomeTeamName": "Home",
                    "AwayTeamName": "Away",
                }
            ],
            [
                {"id": "orphan", "match_id": "missing"},
                {"id": "near", "match_id": "120"},
            ],
        )

        with patch(
            "api.matches.get_match_database",
            return_value=(client, database),
        ):
            payload = fetch_matches()

        self.assertEqual(payload[0]["shots"], [])

    @patch("api.matches.get_match_database")
    def test_database_client_failure_raises_domain_error(
        self, mock_database
    ):
        mock_database.side_effect = ServerSelectionTimeoutError(
            "private timeout details"
        )

        with self.assertRaises(MatchDatabaseError) as error:
            fetch_matches()

        self.assertNotIn(
            "private timeout details",
            str(error.exception),
        )

    @patch(
        "api.views.fetch_matches",
        side_effect=MatchDatabaseError(
            "private connection and provider timeout details"
        ),
    )
    def test_database_failure_returns_safe_503(self, mock_fetch):
        response = APIClient().get("/api/matches/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"detail": "Match data is temporarily unavailable."},
        )
        response_body = response.content.decode()
        self.assertNotIn("private connection", response_body)
        self.assertNotIn("provider", response_body)
        mock_fetch.assert_called_once_with()
