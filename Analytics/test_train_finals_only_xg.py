import csv
import tempfile
import unittest
from pathlib import Path

from Analytics.train_finals_only_xg import DEFAULT_CSV, MATCH_CSV, load_rows, run


class FinalsOnlyTests(unittest.TestCase):
    def test_each_final_is_held_out_once_and_coverage_matches_heuristic(self):
        report, _ = run(DEFAULT_CSV, MATCH_CSV, 'checked_in_finals_csv')
        self.assertEqual(report['matches'], 14)
        self.assertEqual(report['shots']['non_shootout_shots'], 429)
        self.assertEqual(report['shots']['unsupported'], 182)
        self.assertEqual(report['pooled']['shots'], 247)
        finals = {fold['test_match_id'] for fold in report['folds']}
        self.assertEqual(len(finals), 14)
        for fold in report['folds']:
            self.assertEqual(set(fold['training_match_ids']), finals - {fold['test_match_id']})
        self.assertEqual(len({shot['shot_id'] for shot in report['predictions']}), 247)
        self.assertTrue(all(0 <= shot['trained'] <= 1 for shot in report['predictions']))
        self.assertEqual(report['shot_type_subgroups']['penalties']['shots'], 6)

    def test_missing_shot_type_stays_unknown_and_is_not_a_training_input(self):
        with DEFAULT_CSV.open(newline='') as source:
            rows = list(csv.DictReader(source))
        cols = [k for k in rows[0] if k != 'ShotTypeName']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'shots.csv'
            with path.open('w', newline='') as output:
                writer = csv.DictWriter(output, fieldnames=cols, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(rows)
            before, _ = load_rows(DEFAULT_CSV, MATCH_CSV)
            after, _ = load_rows(path, MATCH_CSV)
            self.assertEqual([row['features'] for row in before], [row['features'] for row in after])
            self.assertTrue(all(row['penalty'] is None for row in after))

    def test_external_match_cannot_enter_dataset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'matches.csv'
            path.write_text(MATCH_CSV.read_text() + '99999,2022-01-01,0,0,A,A,B,B,Stadium,Referee\n')
            with self.assertRaisesRegex(ValueError, 'project finals'):
                load_rows(DEFAULT_CSV, path)
