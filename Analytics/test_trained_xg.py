"""Regression tests for the opt-in runtime and its shipped coefficients."""

import json
import tempfile
import unittest
from pathlib import Path

from Analytics import trained_xg
from Analytics.xg_geometry import (
    PENALTY_AREA_DEPTH_METERS, PENALTY_AREA_WIDTH_METERS,
    PITCH_LENGTH_METERS, PITCH_WIDTH_METERS,
)


SHOT = {'x': 94 / 105 * 100, 'y': 50, 'body_part': 'right_foot'}


class TrainedXGTests(unittest.TestCase):
    def test_artifact_and_penalty_area_boundaries(self):
        model = trained_xg.load_model()
        self.assertEqual(model.version, 'final-xg-v2')
        front = (PITCH_LENGTH_METERS - PENALTY_AREA_DEPTH_METERS) / PITCH_LENGTH_METERS * 100
        lower = (PITCH_WIDTH_METERS - PENALTY_AREA_WIDTH_METERS) / 2 / PITCH_WIDTH_METERS * 100
        upper = (PITCH_WIDTH_METERS + PENALTY_AREA_WIDTH_METERS) / 2 / PITCH_WIDTH_METERS * 100
        for x, y in ((front, 50), (90, lower), (90, upper), (100, 50)):
            with self.subTest(x=x, y=y):
                probability = model.predict(dict(SHOT, x=x, y=y))
                self.assertIsNotNone(probability)
                self.assertTrue(0 <= probability <= 1)

    def test_outside_penalty_area_is_unsupported_even_with_penalty_flag(self):
        front = (PITCH_LENGTH_METERS - PENALTY_AREA_DEPTH_METERS) / PITCH_LENGTH_METERS * 100
        lower = (PITCH_WIDTH_METERS - PENALTY_AREA_WIDTH_METERS) / 2 / PITCH_WIDTH_METERS * 100
        upper = (PITCH_WIDTH_METERS + PENALTY_AREA_WIDTH_METERS) / 2 / PITCH_WIDTH_METERS * 100
        for x, y in ((front - 0.00001, 50), (90, lower - 0.00001),
                     (90, upper + 0.00001), (50, 50)):
            for penalty in (False, True):
                with self.subTest(x=x, y=y, penalty=penalty):
                    self.assertIsNone(trained_xg.compute_xg(dict(SHOT, x=x, y=y, is_penalty=penalty)))

    def test_undefined_goalposts_are_unsupported(self):
        for post in (34 - 3.66, 34 + 3.66):
            y = post / 68 * 100
            self.assertIsNone(trained_xg.compute_xg(dict(SHOT, x=100, y=y)))
            self.assertIsNotNone(trained_xg.compute_xg(dict(SHOT, x=99.99999, y=y)))

    def test_invalid_or_missing_inputs_are_rejected(self):
        for shot in (None, {}, {'x': 50, 'y': 50}, dict(SHOT, x=True),
                     dict(SHOT, x=-1), dict(SHOT, x=10**1000), dict(SHOT, y=101), dict(SHOT, x=float('nan')),
                     dict(SHOT, y=float('inf')), dict(SHOT, body_part=None),
                     dict(SHOT, is_penalty='false'), dict(SHOT, is_penalty=None)):
            with self.subTest(shot=shot), self.assertRaises(ValueError):
                trained_xg.compute_xg(shot)

    def test_penalties_are_explicit_and_legacy_inputs_are_supported(self):
        regular = trained_xg.compute_xg(SHOT)
        self.assertEqual(regular, trained_xg.compute_xg(dict(SHOT, is_penalty=False)))
        self.assertGreater(trained_xg.compute_xg(dict(SHOT, is_penalty=True)), regular)

    def test_outcome_and_provider_xg_do_not_influence_scoring(self):
        self.assertEqual(trained_xg.compute_xg(dict(SHOT, outcome='goal', statsbomb_xg=1)),
                         trained_xg.compute_xg(dict(SHOT, outcome='saved', statsbomb_xg=0)))

    def test_body_part_normalization(self):
        self.assertEqual(trained_xg.compute_xg(dict(SHOT, body_part='unknown')),
                         trained_xg.compute_xg(dict(SHOT, body_part='other')))
        self.assertEqual(trained_xg.compute_xg(dict(SHOT, body_part='RIGHT Foot')),
                         trained_xg.compute_xg(SHOT))

    def test_model_loading_fails_explicitly(self):
        data = json.loads(trained_xg.DEFAULT_ARTIFACT.read_text())
        invalid = [None, dict(data, schema_version=True), dict(data, features=[]),
                   dict(data, shot_scope='full_pitch'),
                   {key: value for key, value in data.items() if key != 'shot_scope'},
                   dict(data, coefficients=[0]), dict(data, intercept=float('nan')),
                   dict(data, intercept=True), dict(data, model_version=' ')]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'artifact.json'
            with self.assertRaises(trained_xg.ModelArtifactError):
                trained_xg.load_model(path)
            for payload in ['not JSON', *(json.dumps(item) for item in invalid)]:
                path.write_text(payload)
                with self.subTest(payload=payload), self.assertRaises(trained_xg.ModelArtifactError):
                    trained_xg.load_model(path)

    def test_sigmoid_handles_extreme_logits(self):
        for intercept, expected in ((1000, 1), (-1000, 0)):
            model = trained_xg.LogisticXG('test', intercept, (0,) * len(trained_xg.FEATURES))
            self.assertEqual(model.predict(SHOT), expected)
