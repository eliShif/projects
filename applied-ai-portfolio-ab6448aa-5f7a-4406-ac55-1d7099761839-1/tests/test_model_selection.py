import contextlib, io, json, tempfile, unittest
from pathlib import Path
import numpy as np
try:
    import pandas as pd
except ImportError:  # pandas is declared in requirements-analysis.txt, not in requirements.txt
    raise unittest.SkipTest('pandas is not installed; run: pip install -r requirements-analysis.txt')
from portfolio.model_selection import GRID, build_model, cv_average_precision, main, run, tune
from portfolio.pandas_analysis import FEATURE_COLUMNS, SPLITS


def toy_table(seed=0, sizes=(60, 40, 60)):
    """Synthetic feature table: every fourth actor is positive and shifted on two features."""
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


def xy(table, split='train'):
    part = table[table['split'] == split]
    return part[list(FEATURE_COLUMNS)].to_numpy(), part['label'].to_numpy()


class BuildModelTests(unittest.TestCase):
    def test_every_configuration_fits_and_scores(self):
        x, y = xy(toy_table())
        for name, grid in GRID.items():
            for params in grid:
                probabilities = build_model(name, params, 3).fit(x, y).predict_proba(x)
                self.assertEqual(probabilities.shape, (len(y), 2), (name, params))

    def test_unknown_model_or_wrong_parameters_are_errors(self):
        with self.assertRaises(ValueError):
            build_model('svm', {'C': 1.0}, 0)
        with self.assertRaises(ValueError):
            build_model('logistic_regression', {'n_estimators': 5}, 0)
        with self.assertRaises(ValueError):
            build_model('gradient_boosting', {'n_estimators': 5}, 0)


class CrossValidationTests(unittest.TestCase):
    def test_scores_are_reported_and_deterministic(self):
        x, y = xy(toy_table())
        first = cv_average_precision('logistic_regression', {'C': 1.0}, x, y, seed=1, folds=5)
        again = cv_average_precision('logistic_regression', {'C': 1.0}, x, y, seed=1, folds=5)
        self.assertEqual(first, again)
        self.assertEqual(first['folds'], 5)
        self.assertGreater(first['mean'], 0.8)  # the toy classes are well separated; chance is 0.25
        self.assertGreaterEqual(first['std'], 0.0)

    def test_invalid_folds_and_shapes_are_errors(self):
        x, y = xy(toy_table())
        for bad in (1, 0, True, 2.5):
            with self.assertRaises(ValueError):
                cv_average_precision('logistic_regression', {'C': 1.0}, x, y, 0, bad)
        with self.assertRaises(ValueError):
            cv_average_precision('logistic_regression', {'C': 1.0}, x, y[:-1], 0, 3)

    def test_too_few_rows_in_a_class_is_an_error(self):
        x, y = xy(toy_table())  # 15 positives
        with self.assertRaises(ValueError):
            cv_average_precision('logistic_regression', {'C': 1.0}, x, y, 0, 16)
        with self.assertRaises(ValueError):
            cv_average_precision('logistic_regression', {'C': 1.0}, x, np.zeros(len(y), dtype=int), 0, 3)


class TuneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = toy_table()
        cls.result = tune(cls.table, seed=4, folds=5)

    def test_every_configuration_is_a_trial_with_cv_and_validation_scores(self):
        trials = self.result['trials']
        self.assertEqual(len(trials), sum(len(g) for g in GRID.values()))
        for t in trials:
            self.assertIn(t['model'], GRID)
            for key in ('cv_average_precision_mean', 'validation_average_precision', 'validation_roc_auc'):
                self.assertTrue(0.0 <= t[key] <= 1.0, (t, key))

    def test_selection_follows_validation_average_precision(self):
        best = max(t['validation_average_precision'] for t in self.result['trials'])
        chosen = [t for t in self.result['trials']
                  if t['model'] == self.result['selected']['model'] and t['params'] == self.result['selected']['params']]
        self.assertEqual(len(chosen), 1)
        self.assertEqual(chosen[0]['validation_average_precision'], best)

    def test_test_split_beats_the_majority_baseline(self):
        test, baseline = self.result['test'], self.result['majority_baseline_test']
        self.assertEqual((baseline['recall'], baseline['f1']), (0.0, 0.0))
        self.assertGreater(test['f1'], 0.5)
        self.assertGreater(test['roc_auc'], 0.8)
        self.assertEqual((test['actors'], test['positives']), (60, 15))

    def test_run_is_deterministic(self):
        self.assertEqual(tune(self.table, seed=4, folds=5), self.result)

    def test_test_labels_do_not_influence_selection_or_threshold(self):
        changed = self.table.copy()
        mask = changed['split'] == 'test'
        changed.loc[mask, 'label'] = changed.loc[mask, 'label'].to_numpy()[::-1]  # same class counts, other actors
        other = tune(changed, seed=4, folds=5)
        self.assertEqual(other['trials'], self.result['trials'])
        self.assertEqual(other['selected'], self.result['selected'])
        self.assertEqual(other['selected_threshold'], self.result['selected_threshold'])
        self.assertNotEqual(other['test'], self.result['test'])

    def test_invalid_tables_are_errors(self):
        with self.assertRaises(ValueError):
            tune(self.table.drop(columns=['max_failures_120s']))
        with self.assertRaises(ValueError):
            tune(self.table[self.table['split'] != 'test'])
        with self.assertRaises(ValueError):
            tune(self.table, folds=1)

    def test_single_class_validation_split_is_an_error(self):
        broken = self.table.copy()
        broken.loc[broken['split'] == 'validation', 'label'] = 0
        with self.assertRaises(ValueError):
            tune(broken)


class RunTests(unittest.TestCase):
    SIZES = dict(train_episodes=60, validation_episodes=40, test_episodes=60)

    def test_run_is_clean_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, code = run(Path(tmp) / 'run', **self.SIZES)
            out = Path(tmp) / 'run'
            for name in ('summary.json', 'REPORT.md', 'model_selection_warehouse.db'):
                self.assertTrue((out / name).exists(), name)
            saved = json.loads((out / 'summary.json').read_text())
            report = (out / 'REPORT.md').read_text()
        self.assertEqual(code, 0)
        self.assertEqual(summary['integrity_problems'], [])
        self.assertEqual(saved['data_kind'], 'synthetic')
        self.assertEqual(len(saved['tuning']['trials']), sum(len(g) for g in GRID.values()))
        self.assertGreater(summary['isolation_forest_test']['roc_auc'], 0.0)
        self.assertIn('## Limits', report)
        self.assertIn('Isolation Forest', report)

    def test_invalid_arguments_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in (0, 39, 271, True, 'x'):
                with self.assertRaises(ValueError):
                    run(Path(tmp) / 'bad', train_episodes=bad)
            with self.assertRaises(ValueError):
                run(Path(tmp) / 'bad', folds=1, **self.SIZES)
            with self.assertRaises(ValueError):
                run(Path(tmp) / 'bad', folds=50, **self.SIZES)  # fewer positives than folds


class CommandLineTests(unittest.TestCase):
    def test_cli_success_prints_one_json_line(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as stdout:
            code = main(['--out', tmp, '--train-episodes', '60', '--validation-episodes', '40',
                         '--test-episodes', '60', '--folds', '3'])
        self.assertEqual(code, 0)
        printed = json.loads(stdout.getvalue())
        self.assertEqual(printed['integrity_problems'], [])
        self.assertIn(printed['selected']['model'], GRID)

    def test_cli_usage_errors_exit_2(self):
        for extra in (['--test-episodes', '5'], ['--folds', '1']):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(['--out', tmp, *extra])
            self.assertEqual(caught.exception.code, 2, extra)


if __name__ == '__main__':
    unittest.main()
