import copy, json, tempfile, unittest
from pathlib import Path
import numpy as np
try:
    import pandas as pd
except ImportError:  # pandas is declared in requirements-analysis.txt, not in requirements.txt
    raise unittest.SkipTest('pandas is not installed; run: pip install -r requirements-analysis.txt')
from portfolio.pandas_analysis import flagged_by_scenario, insights, render, run


def metrics(f1, roc_auc=0.9):
    return {'f1': f1, 'roc_auc': roc_auc, 'precision': 0.5, 'recall': 0.5, 'false_positive_rate': 0.1}


def make_summary(**overrides):
    summary = {
        'integrity_problems': [], 'sql_pandas_mismatches': [],
        'data_quality': {'rows': 10, 'actors': 2, 'problems': []},
        'limitations': ['synthetic'],
        'isolation_forest_test': metrics(0.5),
        'supervised': {
            'selected_model': 'logistic_regression', 'validation': {}, 'test': metrics(0.8),
            'majority_baseline_test': metrics(0.0, 0.5),
            'test_by_scenario': {'benign': {'actors': 30, 'flagged': 0},
                                 'burst_then_success': {'actors': 4, 'flagged': 4}},
            'validation_permutation_importance': [{'feature': 'max_failures_120s', 'mean_decrease': 0.25},
                                                  {'feature': 'n_events', 'mean_decrease': 0.0}]}}
    summary.update(overrides)
    return summary


class FlaggedByScenarioTests(unittest.TestCase):
    def part(self):
        return pd.DataFrame({'scenario': ['benign', 'benign', 'workload_exec', 'workload_exec', 'workload_exec']},
                            index=list('abcde'))

    def test_counts_match_a_hand_computation(self):
        result = flagged_by_scenario(self.part(), np.array([0.9, 0.1, 0.8, 0.5, 0.4]), 0.5)
        self.assertEqual(result, {'benign': {'actors': 2, 'flagged': 1},
                                  'workload_exec': {'actors': 3, 'flagged': 2}})

    def test_without_scenario_column_the_result_is_empty(self):
        self.assertEqual(flagged_by_scenario(self.part().drop(columns=['scenario']), np.zeros(5), 0.5), {})

    def test_wrong_number_of_scores_is_an_error(self):
        with self.assertRaises(ValueError):
            flagged_by_scenario(self.part(), np.zeros(4), 0.5)


class InsightsTests(unittest.TestCase):
    def test_clean_summary_gives_findings_and_a_seed_recommendation(self):
        result = insights(make_summary())
        self.assertIn('F1 0.800', result['findings'][0])
        self.assertIn('F1 0.500', result['findings'][0])
        self.assertTrue(any('max_failures_120s' in item for item in result['findings']))
        self.assertTrue(any('no problems' in item for item in result['findings']))
        self.assertFalse(any('Scenario ' in item for item in result['findings']))
        self.assertTrue(any('several seeds' in item for item in result['recommendations']))
        self.assertTrue(any('Keep the supervised model' in item for item in result['recommendations']))

    def test_missed_scenarios_false_positives_and_weaker_model_are_called_out(self):
        summary = make_summary(isolation_forest_test=metrics(0.9))
        summary['supervised']['test_by_scenario'] = {'benign': {'actors': 30, 'flagged': 3},
                                                     'slow_password_guessing': {'actors': 5, 'flagged': 2}}
        result = insights(summary)
        self.assertTrue(any('slow_password_guessing: 2 of 5' in item for item in result['findings']))
        self.assertTrue(any('3 of 30 benign' in item for item in result['findings']))
        text = ' '.join(result['recommendations'])
        self.assertIn('does not beat Isolation Forest', text)
        self.assertIn('missed actors', text)
        self.assertIn('change tickets', text)

    def test_integrity_problems_are_reported_first_in_recommendations(self):
        result = insights(make_summary(integrity_problems=['duplicate_ids: 2']))
        self.assertTrue(any('duplicate_ids: 2' in item for item in result['findings']))
        self.assertTrue(result['recommendations'][0].startswith('Resolve the integrity problems'))

    def test_summary_without_scenario_breakdown_still_works(self):
        summary = copy.deepcopy(make_summary())
        del summary['supervised']['test_by_scenario']
        self.assertTrue(insights(summary)['recommendations'])

    def test_incomplete_summary_is_an_error(self):
        summary = make_summary()
        del summary['isolation_forest_test']
        with self.assertRaises(KeyError):
            insights(summary)

    def test_render_includes_the_section_only_when_insights_exist(self):
        summary = make_summary()
        self.assertNotIn('Findings and recommendations', render(summary))
        summary['insights'] = insights(summary)
        report = render(summary)
        self.assertIn('## Findings and recommendations', report)
        self.assertIn('### Recommendations', report)
        self.assertLess(report.index('## Findings and recommendations'), report.index('## Limits'))


class RunInsightsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / 'run'
        cls.summary, cls.code = run(cls.out, train_episodes=60, validation_episodes=40, test_episodes=60)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_scenario_breakdown_covers_every_test_actor(self):
        scenarios = self.summary['supervised']['test_by_scenario']
        self.assertEqual(sum(v['actors'] for v in scenarios.values()), 60)
        self.assertEqual(sum(v['actors'] for name, v in scenarios.items() if name != 'benign'), 15)
        self.assertEqual(sum(v['flagged'] for name, v in scenarios.items() if name != 'benign'),
                         self.summary['supervised']['test']['tp'])
        self.assertEqual(scenarios['benign']['flagged'], self.summary['supervised']['test']['fp'])

    def test_insights_are_saved_and_rendered(self):
        saved = json.loads((self.out / 'summary.json').read_text())
        self.assertEqual(saved['insights'], self.summary['insights'])
        self.assertTrue(saved['insights']['findings'] and saved['insights']['recommendations'])
        self.assertIn('## Findings and recommendations', (self.out / 'REPORT.md').read_text())


if __name__ == '__main__':
    unittest.main()
