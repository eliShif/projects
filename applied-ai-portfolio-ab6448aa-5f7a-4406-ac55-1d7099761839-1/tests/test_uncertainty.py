import contextlib, io, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
from portfolio.common import wilson
from portfolio.uncertainty import (
    bootstrap_intervals, compare, mcnemar_exact, paired_f1_difference, predictions, verdict, wilson_intervals)

try:
    import pandas as pd
    HAVE_PANDAS = True
except ImportError:  # pandas is declared in requirements-analysis.txt, not in requirements.txt
    HAVE_PANDAS = False

# Hand-computed fixture: tp=3, fp=1, fn=1, tn=3, so precision = recall = F1 = 0.75 and FPR = 0.25.
Y = [1, 1, 1, 1, 0, 0, 0, 0]
PRED = [1, 1, 1, 0, 1, 0, 0, 0]


class PredictionTests(unittest.TestCase):
    def test_threshold_is_inclusive(self):
        self.assertEqual(predictions([0.1, 0.5, 0.9], 0.5).tolist(), [0, 1, 1])

    def test_non_finite_or_empty_scores_are_errors(self):
        for bad in ([], [0.1, float('nan')], [[0.1, 0.2]], [float('inf')]):
            with self.assertRaises(ValueError, msg=bad):
                predictions(bad, 0.5)


class WilsonTests(unittest.TestCase):
    def test_counts_and_intervals_match_the_hand_computation(self):
        result = wilson_intervals(Y, PRED)
        self.assertEqual((result['precision']['successes'], result['precision']['total']), (3, 4))
        self.assertEqual((result['recall']['successes'], result['recall']['total']), (3, 4))
        self.assertEqual((result['false_positive_rate']['successes'], result['false_positive_rate']['total']), (1, 4))
        self.assertAlmostEqual(result['recall']['estimate'], 0.75)
        self.assertEqual(result['recall']['ci95'], wilson(3, 4))
        low, high = result['false_positive_rate']['ci95']
        self.assertLess(low, 0.25)
        self.assertGreater(high, 0.25)

    def test_precision_without_predicted_positives_is_undefined_not_zero(self):
        result = wilson_intervals(Y, [0] * 8)
        self.assertIsNone(result['precision']['estimate'])
        self.assertIsNone(result['precision']['ci95'])
        self.assertEqual(result['recall']['estimate'], 0.0)


class BootstrapTests(unittest.TestCase):
    def test_point_estimates_match_the_hand_computation(self):
        result = bootstrap_intervals(Y, PRED, draws=400)
        for name, expected in (('precision', 0.75), ('recall', 0.75), ('f1', 0.75), ('false_positive_rate', 0.25)):
            self.assertAlmostEqual(result[name]['estimate'], expected, msg=name)
            low, high = result[name]['ci95']
            self.assertLessEqual(low, high)
            self.assertTrue(0.0 <= low and high <= 1.0)

    def test_result_is_deterministic_for_a_seed_and_changes_with_it(self):
        first = bootstrap_intervals(Y, PRED, draws=400, seed=3)
        self.assertEqual(first, bootstrap_intervals(Y, PRED, draws=400, seed=3))
        self.assertNotEqual(first, bootstrap_intervals(Y, PRED, draws=400, seed=4))

    def test_more_actors_give_a_narrower_interval(self):
        small = bootstrap_intervals(Y, PRED, draws=1000)['f1']['ci95']
        large = bootstrap_intervals(Y * 10, PRED * 10, draws=1000)['f1']['ci95']
        self.assertLess(large[1] - large[0], small[1] - small[0])

    def test_perfect_detector_has_a_degenerate_interval(self):
        result = bootstrap_intervals(Y, Y, draws=300)
        for name in ('precision', 'recall', 'f1'):
            self.assertEqual(result[name]['ci95'], [1.0, 1.0], name)
        self.assertEqual(result['false_positive_rate']['ci95'], [0.0, 0.0])

    def test_undefined_resamples_are_counted_not_zero_filled(self):
        result = bootstrap_intervals(Y, [1, 0, 0, 0, 0, 0, 0, 0], draws=400)
        self.assertEqual(result['precision']['estimate'], 1.0)
        self.assertGreater(result['precision']['undefined_draws'], 0)
        self.assertEqual(result['precision']['ci95'], [1.0, 1.0])  # every defined draw has precision 1


class PairedAndTestTests(unittest.TestCase):
    def test_identical_detectors_have_zero_difference(self):
        paired = paired_f1_difference(Y, PRED, PRED, draws=300)
        self.assertEqual((paired['f1_difference'], paired['ci95'], paired['share_of_draws_a_higher']),
                         (0.0, [0.0, 0.0], 0.0))

    def test_perfect_against_inverted_detector(self):
        y = ([1, 0] * 20)
        inverted = [1 - v for v in y]
        paired = paired_f1_difference(y, y, inverted, draws=300)
        self.assertEqual(paired['f1_difference'], 1.0)
        self.assertEqual(paired['ci95'], [1.0, 1.0])
        self.assertEqual(paired['share_of_draws_a_higher'], 1.0)
        test = mcnemar_exact(y, y, inverted)
        self.assertEqual((test['only_a_correct'], test['only_b_correct']), (40, 0))
        self.assertLess(test['p_value'], 1e-9)

    def test_mcnemar_matches_the_exact_binomial_by_hand(self):
        # 10 positives and 2 negatives (the labels need both classes): 7 actors only a gets right,
        # 1 actor only b gets right, and 4 actors both get right.
        y = [1] * 10 + [0] * 2
        a = [1] * 7 + [0] + [1, 1] + [0, 0]
        b = [0] * 7 + [1] + [1, 1] + [0, 0]
        test = mcnemar_exact(y, a, b)
        self.assertEqual((test['only_a_correct'], test['only_b_correct']), (7, 1))
        self.assertAlmostEqual(test['p_value'], 2 * (1 + 8) / 256)  # 2 * P(X <= 1), X ~ Binomial(8, 0.5)

    def test_mcnemar_without_discordant_actors_has_p_one(self):
        self.assertEqual(mcnemar_exact(Y, PRED, PRED)['p_value'], 1.0)


class VerdictTests(unittest.TestCase):
    def paired(self, low, high):
        return {'f1_difference': (low + high) / 2, 'ci95': [low, high]}

    def test_supported_when_interval_and_test_agree(self):
        result = verdict('a', 'b', self.paired(0.05, 0.3), {'p_value': 0.01, 'only_a_correct': 9, 'only_b_correct': 1})
        self.assertEqual(result['status'], 'supported')
        self.assertIn('a is better', result['text'])

    def test_supported_for_the_second_detector(self):
        result = verdict('a', 'b', self.paired(-0.3, -0.05),
                         {'p_value': 0.01, 'only_a_correct': 1, 'only_b_correct': 9})
        self.assertEqual(result['status'], 'supported')
        self.assertIn('b is better', result['text'])

    def test_mixed_when_only_one_check_favours_a_detector(self):
        only_interval = verdict('a', 'b', self.paired(0.01, 0.2), {'p_value': 0.3, 'only_a_correct': 5, 'only_b_correct': 2})
        only_test = verdict('a', 'b', self.paired(-0.05, 0.2), {'p_value': 0.01, 'only_a_correct': 9, 'only_b_correct': 1})
        self.assertEqual((only_interval['status'], only_test['status']), ('mixed', 'mixed'))

    def test_opposite_directions_are_mixed_not_supported(self):
        result = verdict('a', 'b', self.paired(0.05, 0.3), {'p_value': 0.01, 'only_a_correct': 1, 'only_b_correct': 9})
        self.assertEqual(result['status'], 'mixed')

    def test_not_distinguishable_when_both_checks_are_inconclusive(self):
        result = verdict('a', 'b', self.paired(-0.1, 0.1), {'p_value': 0.5, 'only_a_correct': 3, 'only_b_correct': 2})
        self.assertEqual(result['status'], 'not_distinguishable')
        self.assertIn('not distinguishable', result['text'])

    def test_invalid_alpha_is_an_error(self):
        for alpha in (0, 1, -0.1, 2):
            with self.assertRaises(ValueError):
                verdict('a', 'b', self.paired(0, 1), {'p_value': 1.0, 'only_a_correct': 0, 'only_b_correct': 0}, alpha)


class CompareTests(unittest.TestCase):
    def test_clearly_better_detector_is_supported(self):
        rng = np.random.default_rng(5)
        y = (np.arange(200) % 4 == 0).astype(int)
        weak = np.where(rng.random(200) < 0.4, 1 - y, y)  # 40% of the answers flipped
        result = compare(y, y, weak, 'oracle', 'noisy', draws=500)
        self.assertEqual(result['verdict']['status'], 'supported')
        self.assertGreater(result['paired_f1_difference']['ci95'][0], 0.0)
        self.assertEqual((result['actors'], result['positives']), (200, 50))
        self.assertEqual(result['oracle']['bootstrap']['f1']['estimate'], 1.0)

    def test_two_equally_noisy_detectors_are_not_distinguished(self):
        # Same number and type of errors (identical confusion counts), on partly different actors:
        # 10 actors where only a errs and 10 where only b errs, so the McNemar counts are 10 against 10.
        y = (np.arange(120) % 4 == 0).astype(int)
        pos = [i for i in range(120) if y[i] == 1]
        neg = [i for i in range(120) if y[i] == 0]
        shared = pos[:10] + neg[:10]
        a, b = y.copy(), y.copy()
        a[shared + pos[10:15] + neg[10:15]] ^= 1
        b[shared + pos[15:20] + neg[15:20]] ^= 1
        result = compare(y, a, b, 'a', 'b', draws=500)
        self.assertEqual(result['paired_f1_difference']['f1_difference'], 0.0)
        self.assertEqual((result['mcnemar']['only_a_correct'], result['mcnemar']['only_b_correct']), (10, 10))
        self.assertEqual(result['mcnemar']['p_value'], 1.0)
        self.assertEqual(result['verdict']['status'], 'not_distinguishable')

    def test_json_serialisable(self):
        json.dumps(compare(Y, PRED, [1, 1, 0, 0, 1, 0, 0, 0], 'a', 'b', draws=300), allow_nan=False)


class InvalidInputTests(unittest.TestCase):
    def test_labels_and_predictions_are_validated(self):
        with self.assertRaises(ValueError):
            bootstrap_intervals([1, 1, 1, 1], [1, 0, 1, 0])  # one class
        with self.assertRaises(ValueError):
            bootstrap_intervals(Y, PRED[:-1])  # length mismatch
        with self.assertRaises(ValueError):
            bootstrap_intervals(Y, [0.5] * 8)  # not binary
        with self.assertRaises(ValueError):
            wilson_intervals([], [])
        with self.assertRaises(ValueError):
            mcnemar_exact(Y, PRED, [1, 0])

    def test_mcnemar_and_paired_difference_reject_single_class_labels(self):
        # Regression: a fixture with only positive labels is rejected by the shared label check.
        y = [1] * 10
        with self.assertRaises(ValueError):
            mcnemar_exact(y, [1] * 10, [0] * 10)
        with self.assertRaises(ValueError):
            paired_f1_difference(y, [1] * 10, [0] * 10, draws=300)

    def test_draws_are_bounded(self):
        for draws in (10, 199, 20001, True, 500.0, None):
            with self.assertRaises(ValueError, msg=draws):
                bootstrap_intervals(Y, PRED, draws=draws)
            with self.assertRaises(ValueError, msg=draws):
                paired_f1_difference(Y, PRED, PRED, draws=draws)

    def test_detector_names_must_differ(self):
        with self.assertRaises(ValueError):
            compare(Y, PRED, PRED, 'same', 'same', draws=300)


def toy_table(seed=0, sizes=(60, 40, 60)):
    from portfolio.pandas_analysis import FEATURE_COLUMNS, SPLITS
    rng = np.random.default_rng(seed)
    rows = []
    for split, size in zip(SPLITS, sizes):
        for i in range(size):
            label = int(i % 4 == 0)
            row = {c: float(rng.normal()) for c in FEATURE_COLUMNS}
            row['max_failures_120s'] += 3.0 * label
            row['n_prod_secret_reads'] += 2.0 * label
            row.update(actor=f'{split}-{i}', label=label, split=split, scenario='attack' if label else 'benign')
            rows.append(row)
    return pd.DataFrame(rows).set_index('actor')


@unittest.skipUnless(HAVE_PANDAS, 'pandas is not installed; run: pip install -r requirements-analysis.txt')
class PipelineTests(unittest.TestCase):
    def test_fit_selected_agrees_with_the_supervised_experiment(self):
        from portfolio.pandas_analysis import evaluate, supervised_experiment
        from portfolio.uncertainty import fit_selected
        table = toy_table()
        fitted = fit_selected(table, seed=3)
        reference = supervised_experiment(table, seed=3)
        self.assertEqual(fitted['model'], reference['selected_model'])
        self.assertEqual(fitted['threshold'], reference['selected_threshold'])
        test = table[table['split'] == 'test']
        self.assertEqual(evaluate(test, fitted['test_scores'], fitted['threshold']), reference['test'])

    def test_test_labels_do_not_influence_selection_or_threshold(self):
        from portfolio.uncertainty import fit_selected
        table = toy_table()
        flipped = table.copy()
        mask = flipped['split'] == 'test'
        flipped.loc[mask, 'label'] = 1 - flipped.loc[mask, 'label']
        first, second = fit_selected(table, seed=3), fit_selected(flipped, seed=3)
        self.assertEqual((first['model'], first['threshold']), (second['model'], second['threshold']))
        np.testing.assert_array_equal(first['test_scores'], second['test_scores'])

    def test_empty_split_is_an_error(self):
        from portfolio.uncertainty import fit_selected
        table = toy_table()
        with self.assertRaises(ValueError):
            fit_selected(table[table['split'] != 'test'], seed=3)

    def test_run_writes_report_and_summary(self):
        from portfolio.uncertainty import run
        with tempfile.TemporaryDirectory() as tmp:
            summary, code = run(tmp, 60, 40, 60, seed=7, draws=200)
            self.assertEqual(code, 0)
            self.assertEqual(summary['integrity_problems'], [])
            self.assertEqual(summary['data_kind'], 'synthetic')
            stored = json.loads((Path(tmp) / 'summary.json').read_text())
            self.assertEqual((stored['comparison']['actors'], stored['comparison']['positives']), (60, 15))
            report = (Path(tmp) / 'REPORT.md').read_text()
            for text in ('synthetic', 'Percentile-bootstrap', 'Wilson', 'McNemar', 'isolation_forest', '## Limits'):
                self.assertIn(text, report)
            self.assertIn(stored['comparison']['verdict']['status'], ('supported', 'mixed', 'not_distinguishable'))

    def test_run_is_deterministic(self):
        from portfolio.uncertainty import run
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            first, _ = run(one, 60, 40, 60, seed=7, draws=200)
            second, _ = run(two, 60, 40, 60, seed=7, draws=200)
            self.assertEqual(first['comparison'], second['comparison'])

    def test_integrity_problem_gives_exit_code_one(self):
        from portfolio import model_selection
        from portfolio.uncertainty import run
        original = model_selection.prepare

        def faulty(out, sizes):
            table, raw, problems = original(out, sizes)
            return table, raw, problems + ['injected problem']

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(model_selection, 'prepare', faulty):
            summary, code = run(tmp, 60, 40, 60, draws=200)
        self.assertEqual(code, 1)
        self.assertEqual(summary['integrity_problems'], ['injected problem'])

    def test_invalid_sizes_and_draws_are_errors_before_any_work(self):
        from portfolio.uncertainty import run
        with tempfile.TemporaryDirectory() as tmp:
            for kwargs in ({'train_episodes': 5}, {'test_episodes': 1000}, {'validation_episodes': True},
                           {'draws': 10}):
                with self.assertRaises(ValueError, msg=kwargs):
                    run(tmp, **kwargs)
            self.assertEqual(list(Path(tmp).iterdir()), [])


@unittest.skipUnless(HAVE_PANDAS, 'pandas is not installed; run: pip install -r requirements-analysis.txt')
class CommandLineTests(unittest.TestCase):
    def test_clean_run_prints_one_json_line_and_exits_zero(self):
        from portfolio.uncertainty import main
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = main(['--out', tmp, '--train-episodes', '60', '--validation-episodes', '40',
                             '--test-episodes', '60', '--draws', '200'])
            self.assertEqual(code, 0)
            line = json.loads(buffer.getvalue().strip())
            self.assertEqual(line['integrity_problems'], [])
            self.assertIn(line['verdict'], ('supported', 'mixed', 'not_distinguishable'))

    def test_invalid_arguments_exit_with_usage_error(self):
        from portfolio.uncertainty import main
        with tempfile.TemporaryDirectory() as tmp:
            for extra in (['--train-episodes', '5'], ['--draws', '10']):
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                    main(['--out', tmp, *extra])
                self.assertEqual(raised.exception.code, 2, extra)


if __name__ == '__main__':
    unittest.main()
