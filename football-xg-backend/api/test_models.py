import csv
from pathlib import Path

from django.test import SimpleTestCase

from api.models import Match, Shot

DATA = (
    Path(__file__).resolve().parents[2]
    / "Analytics"
    / "Data"
    / "Clean_Statsbomb_Data"
)


def csv_headers(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as source:
        return next(csv.reader(source))


def columns(model):
    return {
        field.column
        for field in model._meta.concrete_fields
        if not field.primary_key
    }


class ModelSchemaTests(SimpleTestCase):
    def test_match_model_covers_exactly_the_match_csv_columns(self):
        self.assertEqual(columns(Match), set(csv_headers("matchCollection.csv")))

    def test_shot_model_covers_exactly_the_shot_csv_columns(self):
        # ``xg_status`` is written by the xG backfill / scoring export, so it
        # is in MongoDB but not in the raw cleaned CSV.
        self.assertEqual(
            columns(Shot),
            set(csv_headers("shotCollection.csv")) | {"xg_status"},
        )

    def test_models_are_unmanaged_views_of_the_existing_collections(self):
        for model, table in ((Match, "matchCollection"), (Shot, "shotCollection")):
            with self.subTest(model=model.__name__):
                self.assertFalse(model._meta.managed)
                self.assertEqual(model._meta.db_table, table)

    def test_project_xg_and_statsbomb_reference_are_separate_nullable_fields(self):
        for name in ("xg", "statsbomb_xg"):
            with self.subTest(field=name):
                self.assertTrue(Shot._meta.get_field(name).null)
        self.assertEqual(
            {value for value, _ in Shot._meta.get_field("xg_status").choices},
            {"calculated", "unsupported", "pending"},
        )

    def test_shot_validation_keeps_zero_xg_and_rejects_out_of_range(self):
        field = Shot._meta.get_field("xg")

        field.run_validators(0.0)
        field.run_validators(1.0)
        for invalid in (-0.1, 1.1):
            with self.subTest(value=invalid):
                with self.assertRaises(Exception):
                    field.run_validators(invalid)
