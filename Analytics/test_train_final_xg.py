"""Verify provenance-sensitive data transforms and paired evaluation cohorts."""

import json
import tempfile
import unittest
from pathlib import Path

from Analytics.train_final_xg import calibration, evaluate, parse_shot, read_events
from Analytics.trained_xg import load_model, shot_vector


def event(shot_type, period=2, outcome='Saved'):
    return {
        'id': 'example', 'type': {'name': 'Shot'}, 'period': period, 'location': [108, 40],
        'shot': {'type': shot_type, 'body_part': {'name': 'Right Foot'},
                 'outcome': {'name': outcome}, 'statsbomb_xg': 0.75},
    }


class TrainingDataTests(unittest.TestCase):
    def test_penalty_comes_from_type_and_shootouts_are_excluded(self):
        penalty = {'id': 88, 'name': 'Penalty'}
        regular = {'id': 87, 'name': 'Open Play'}
        a, label, reference = parse_shot(event(penalty, outcome='Goal'))
        b, _, _ = parse_shot(event(regular))
        self.assertTrue(a['is_penalty'])
        self.assertFalse(b['is_penalty'])
        self.assertEqual(a['x'], b['x'])
        self.assertEqual(a['y'], 50)
        self.assertEqual(label, 1)
        self.assertEqual(reference, 0.75)
        self.assertNotIn('outcome', a)
        self.assertNotIn('statsbomb_xg', a)
        self.assertIsNone(parse_shot(event(penalty, period=5)))
        with self.assertRaisesRegex(ValueError, 'Conflicting penalty metadata'):
            parse_shot(event({'id': 88, 'name': 'Open Play'}))

    def test_comparisons_are_paired_and_empty_subsets_are_explicit(self):
        inside, _, _ = parse_shot(event({'id': 87, 'name': 'Open Play'}))
        another = dict(inside, x=95)
        rows = [('a', inside, shot_vector(inside), 1, None), ('b', another, shot_vector(another), 0, 0.1)]
        result = evaluate(rows, load_model())
        self.assertEqual(result['all']['trained']['shots'], 2)
        self.assertEqual(result['heuristic_overlap']['trained']['goals'], 1)
        self.assertEqual(result['heuristic_overlap']['heuristic']['shots'], 2)
        self.assertEqual(result['reference_overlap']['trained']['goals'], 0)
        self.assertEqual(result['reference_overlap']['statsbomb']['shots'], 1)
        self.assertIsNone(result['segments']['penalties']['all']['trained']['brier'])

    def test_outside_area_events_are_audited_and_kept_out_of_model_rows(self):
        inside = event({'id': 87, 'name': 'Open Play'})
        outside = dict(event({'id': 87, 'name': 'Open Play'}, outcome='Goal'),
                       id='outside', location=[60, 40])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.json'
            path.write_text(json.dumps([inside, outside]), encoding='utf-8')
            rows, audit = read_events([('match', path)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(audit['counts']['scored'], 1)
        self.assertEqual(audit['counts']['outside_penalty_area'], 1)
        self.assertEqual(audit['counts']['outside_penalty_area_goals'], 1)
        self.assertEqual(audit['counts']['undefined_geometry'], 0)

    def test_calibration_includes_exact_endpoints(self):
        bins = calibration([0, 1, 1], [0, 0.1, 1])
        self.assertEqual([b['lower'] for b in bins], [0, 0.1, 0.9])
        self.assertEqual([b['observed'] for b in bins], [0, 1, 1])
