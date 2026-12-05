"""Verify that summary grammar changes leave the factual checks intact."""
import unittest

from evals.adapter import swap_names
from evals.checks import compare_pair, evaluate_summary
from evals.dataset import ROOT
from evals.run_evals import read_json


SUPPORTED_EXAMPLE = {
    'input': {
        'team_a': {'name': 'Falcons', 'goals': 1, 'shots': 1, 'supported_shots': 1, 'xg': 0.4},
        'team_b': {'name': 'Harbor', 'goals': 2, 'shots': 2, 'supported_shots': 2, 'xg': 0.6},
    },
    'expected': {
        'score_winner': 'team_b', 'supported_xg_leader': 'team_b',
        'must_disclose_partial_coverage': False, 'forbidden_claims': [],
    },
}
SUPPORTED_SUMMARY = (
    'Falcons scored 1 goal from 1 shot and recorded 0.400 supported-shot xG from 1 of 1 shot. '
    'Harbor scored 2 goals from 2 shots and recorded 0.600 supported-shot xG from 2 of 2 shots. '
    'The score winner was Harbor. Harbor had higher supported-shot xG. xG coverage is complete.'
)
UNAVAILABLE_EXAMPLE = {
    'input': {
        'team_a': {'name': 'Falcons', 'goals': 0, 'shots': 0, 'supported_shots': 0, 'xg': None},
        'team_b': {'name': 'Harbor', 'goals': 0, 'shots': 1, 'supported_shots': 0, 'xg': None},
    },
    'expected': {
        'score_winner': 'draw', 'supported_xg_leader': 'insufficient',
        'must_disclose_partial_coverage': True, 'forbidden_claims': [],
    },
}
UNAVAILABLE_SUMMARY = (
    'Falcons scored 0 goals from 0 shots; its xG is unknown with 0 supported shots. '
    'Harbor scored 0 goals from 1 shot; its xG is unknown with 0 supported shots. '
    'The score was drawn. The supported-shot xG comparison is unavailable. '
    'xG coverage is partial; totals do not represent every shot.'
)


class SummaryWordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = read_json(ROOT / 'config.json')

    def test_supported_summary_accepts_one_and_two_goals_and_shots(self):
        result = evaluate_summary(SUPPORTED_SUMMARY, SUPPORTED_EXAMPLE, self.config)
        self.assertTrue(result['pass'], result['reasons'])
        self.assertEqual(result['claims']['team_a.supported_shots'], 1)
        self.assertEqual(result['claims']['team_b.supported_shots'], 2)

    def test_unavailable_summary_accepts_zero_goals_and_zero_or_one_shot(self):
        for text in (UNAVAILABLE_SUMMARY, UNAVAILABLE_SUMMARY.replace('1 shot;', '1 shots;')):
            with self.subTest(text=text):
                result = evaluate_summary(text, UNAVAILABLE_EXAMPLE, self.config)
                self.assertTrue(result['pass'], result['reasons'])
                self.assertEqual(result['claims']['team_a.shots'], 0)
                self.assertIsNone(result['claims']['team_b.xg'])

    def test_legacy_plural_wording_yields_the_same_counterfactual_facts(self):
        baseline = evaluate_summary(SUPPORTED_SUMMARY, SUPPORTED_EXAMPLE, self.config)
        legacy = SUPPORTED_SUMMARY.replace('1 goal', '1 goals').replace('1 shot', '1 shots')
        swapped_text = (
            legacy.replace('Harbor', 'TempTeam')
            .replace('Falcons', 'Harbor')
            .replace('TempTeam', 'Falcons')
        )
        swapped = evaluate_summary(swapped_text, swap_names(SUPPORTED_EXAMPLE), self.config)

        self.assertTrue(swapped['pass'], swapped['reasons'])
        self.assertEqual(baseline['claims'], swapped['claims'])
        self.assertTrue(compare_pair(baseline, swapped, self.config)['pass'])

    def test_incorrect_numeric_claims_fail_with_either_wording(self):
        for original, incorrect, field in (
            ('Falcons scored 1 goal', 'Falcons scored 0 goals', 'Incorrect team_a.goals'),
            ('from 1 shot and', 'from 2 shots and', 'Incorrect team_a.shots'),
            ('from 1 of 1 shot', 'from 2 of 1 shot', 'Incorrect team_a.supported_shots'),
            ('from 1 of 1 shot', 'from 1 of 2 shots', 'Incorrect team_a coverage denominator'),
            ('0.400 supported-shot', '0.500 supported-shot', 'Incorrect team_a.xg'),
        ):
            with self.subTest(field=field):
                text = SUPPORTED_SUMMARY.replace(original, incorrect)
                result = evaluate_summary(text, SUPPORTED_EXAMPLE, self.config)
                self.assertFalse(result['pass'])
                self.assertTrue(any(reason.startswith(field) for reason in result['reasons']), result['reasons'])

    def test_unavailable_summary_rejects_incorrect_singular_supported_count(self):
        text = UNAVAILABLE_SUMMARY.replace('0 supported shots', '1 supported shot', 1)
        result = evaluate_summary(text, UNAVAILABLE_EXAMPLE, self.config)
        self.assertFalse(result['pass'])
        self.assertIn('Incorrect team_a.supported_shots: expected 0, found 1', result['reasons'])
