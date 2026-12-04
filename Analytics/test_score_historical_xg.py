import csv
import math
import unittest

from Analytics.score_historical_xg import DATA, score_history, score_shot, summarize


class HistoricalAcceptanceTests(unittest.TestCase):
    def test_all_historical_shots_and_reference_are_preserved(self):
        scored, report = score_history()
        with (DATA / 'shotCollection.csv').open(encoding='utf-8') as source:
            reference = {row['id']: row['statsbomb_xg'] for row in csv.DictReader(source)}
        self.assertEqual({shot['id']: shot['statsbomb_xg'] for shot in scored}, reference)
        self.assertEqual(len(report['matches']), 14)
        total = report['total']
        self.assertEqual((total['shots'], total['goals'], total['calculated'],
                          total['unsupported'], total['pending']), (429, 47, 247, 182, 0))
        self.assertTrue(all(s['xg'] is None for s in scored if s['xg_status'] == 'unsupported'))
        for match in report['matches']:
            with self.subTest(match=match['match_id']):
                home, away = match['home'], match['away']
                self.assertAlmostEqual(match['home_xgd'], home['xg'] - away['xg'])
                self.assertEqual(match['away_xgd'], -match['home_xgd'])
                for team in (home, away):
                    self.assertEqual(team['goals'], team['official_goals'])
                    self.assertEqual(team['shots'], sum(p['shots'] for p in team['players'].values()))
                    self.assertEqual(team['goals'], sum(p['goals'] for p in team['players'].values()))
                    self.assertAlmostEqual(team['xg'], math.fsum(p['xg'] for p in team['players'].values()
                                                                  if p['xg'] is not None))

    def test_pending_and_unsupported_are_not_zero(self):
        rows = [dict(xg=None, xg_status='pending', outcome='goal'),
                dict(xg=None, xg_status='unsupported', outcome='saved')]
        self.assertIsNone(summarize(rows)['xg'])
        self.assertEqual(summarize(rows)['goals'], 1)
        self.assertEqual(summarize(rows)['pending'], 1)
        self.assertEqual(summarize(rows)['unsupported'], 1)
        self.assertEqual(summarize([dict(xg=0.0, xg_status='calculated', outcome='saved')])['xg'], 0.0)
        with self.assertRaises(ValueError):
            summarize([dict(xg=0.0, xg_status='unsupported', outcome='saved')])

    def test_scoring_excludes_reference_and_outcome(self):
        shot = dict(x=94, y=50, body_part='head')
        self.assertEqual(score_shot(dict(shot, outcome='goal', statsbomb_xg=0.95)),
                         score_shot(dict(shot, outcome='saved', statsbomb_xg=0.01)))
