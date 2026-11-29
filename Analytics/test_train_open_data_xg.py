"""Test the expansion's cohort assignment and source eligibility rules."""

import unittest

from Analytics.train_open_data_xg import collect_metadata, collect_rows, match_split, paired_intervals


class OpenDataTrainingTests(unittest.TestCase):
    def test_latest_fresh_matches_are_reserved_without_splitting_matches(self):
        metadata = {str(i): ('league', f'2020-01-{i:02}') for i in range(1, 11)}
        metadata.update({'11': ('single-match-competition', '2022-01-01')})
        previously_used = {'9', '10'}
        development, holdout = match_split(metadata, previously_used)
        self.assertEqual(holdout, {'7', '8'})
        self.assertEqual(development & holdout, set())
        self.assertEqual(development | holdout, set(metadata))
        self.assertTrue(previously_used <= development)
        self.assertIn('11', development)

    def test_event_files_without_metadata_are_explicitly_unindexed(self):
        indexes = {'data/matches/11/27.json': 'blob'}
        read = lambda _: [{'match_id': 1, 'match_date': '2016-01-01'}]
        self.assertEqual(collect_metadata(indexes, {'1': 'event'}, read),
                         {'1': ('11', '2016-01-01')})
        self.assertEqual(collect_metadata(indexes, {'1': 'event', '2': 'other'}, read)['2'],
                         ('unindexed', ''))
        with self.assertRaisesRegex(ValueError, 'Coverage mismatch'):
            collect_metadata(indexes, {'2': 'event'}, read)

    def test_zero_supported_matches_remain_audited(self):
        def event(event_id, location, period):
            return {'id': event_id, 'type': {'name': 'Shot'}, 'location': location, 'period': period,
                    'shot': {'type': {'id': 88, 'name': 'Penalty'},
                             'body_part': {'name': 'Right Foot'}, 'outcome': {'name': 'Goal'}}}

        source = {'a': [event('outside', [60, 40], 1)],
                  'b': [event('penalty', [108, 40], 1), event('shootout', [108, 40], 5)]}
        rows, audit = collect_rows({'1', '2'}, {'1': 'a', '2': 'b'}, source.__getitem__)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], '2')
        self.assertEqual(audit['counts']['outside_penalty_area'], 1)
        self.assertEqual(audit['counts']['shootout_excluded'], 1)
        self.assertEqual(audit['counts']['penalties_scored'], 1)
        self.assertEqual(audit['matches_without_supported_shots'], ['1'])

    def test_identical_model_probabilities_have_zero_paired_difference(self):
        scores = paired_intervals([('a',), ('a',), ('b',)], [1, 0, 1],
                                  [0.7, 0.1, 0.3], [0.7, 0.1, 0.3], repeats=25)
        for metric in scores.values():
            self.assertEqual(metric['expanded_minus_previous'], 0)
            self.assertEqual(metric['match_bootstrap_95_interval'], [0, 0])
