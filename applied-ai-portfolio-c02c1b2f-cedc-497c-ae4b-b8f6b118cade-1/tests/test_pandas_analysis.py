import contextlib, io, json, tempfile, unittest
from pathlib import Path
import numpy as np
try:
    import pandas as pd
except ImportError:  # pandas is declared in requirements-analysis.txt, not in requirements.txt
    raise unittest.SkipTest('pandas is not installed; run: pip install -r requirements-analysis.txt')
from portfolio.log_warehouse.etl import create_schema
from portfolio.pandas_analysis import (
    FEATURE_COLUMNS, attach_labels, build_features, check_split_integrity, data_quality, evaluate,
    load_events_to_warehouse, main, max_window_count, read_events, reconcile_with_sql, run, select_threshold)
from portfolio.sports_etl.warehouse import connect
from portfolio.telemetry import make_dataset


def frame(*rows):
    return pd.DataFrame(rows, columns=['id', 'actor', 'ts', 'kind', 'country', 'source_ip', 'resource'])


SMALL = frame(
    ('a1', 'a', 0, 'login_failure', 'IL', '192.0.2.1', 'identity'),
    ('a2', 'a', 10, 'login_failure', 'IL', '192.0.2.1', 'identity'),
    ('a3', 'a', 20, 'login_failure', 'IL', '192.0.2.1', 'identity'),
    ('a4', 'a', 30, 'login_success', 'IL', '192.0.2.1', 'identity'),
    ('a5', 'a', 100, 'secret_read', 'US', '192.0.2.2', 'k8s/prod'),
    ('b1', 'b', 5, 'login_success', 'IL', '192.0.2.3', 'identity'))


class WindowCountTests(unittest.TestCase):
    def test_counts_events_inside_the_window(self):
        self.assertEqual(max_window_count([0, 10, 20, 200], [True] * 4, 120), 3)

    def test_window_is_half_open_and_ignores_unmasked_events(self):
        self.assertEqual(max_window_count([0, 120], [True, True], 120), 1)
        self.assertEqual(max_window_count([0, 119], [True, True], 120), 2)
        self.assertEqual(max_window_count([0, 5, 9], [True, False, True], 120), 2)

    def test_unsorted_input_and_empty_input(self):
        self.assertEqual(max_window_count([20, 0, 10], [True, True, True], 120), 3)
        self.assertEqual(max_window_count([], [], 120), 0)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            max_window_count([1, 2], [True], 120)
        with self.assertRaises(ValueError):
            max_window_count([1, 2], [True, True], 0)


class FeatureTests(unittest.TestCase):
    def test_hand_computed_features(self):
        table = build_features(SMALL)
        self.assertEqual(list(table.columns), list(FEATURE_COLUMNS))
        self.assertEqual(list(table.index), ['a', 'b'])
        a, b = table.loc['a'], table.loc['b']
        self.assertEqual((a['n_login_failure'], a['n_login_success'], a['n_secret_read']), (3, 1, 1))
        self.assertEqual((a['n_events'], a['n_countries'], a['n_ips'], a['span_seconds']), (5, 2, 2, 100))
        self.assertEqual((a['n_prod_secret_reads'], a['max_failures_120s']), (1, 3))
        self.assertAlmostEqual(a['failure_ratio'], 0.6)
        self.assertEqual((b['n_events'], b['max_failures_120s'], b['n_prod_secret_reads']), (1, 0, 0))
        self.assertEqual(b['failure_ratio'], 0.0)

    def test_missing_column_and_empty_frame_are_errors(self):
        with self.assertRaises(ValueError):
            build_features(SMALL.drop(columns=['kind']))
        with self.assertRaises(ValueError):
            build_features(SMALL.iloc[0:0])


class DataQualityTests(unittest.TestCase):
    def test_clean_frame_has_no_problems(self):
        result = data_quality(SMALL)
        self.assertEqual((result['rows'], result['actors'], result['problems']), (6, 2, []))

    def test_each_defect_is_reported(self):
        duplicated = pd.concat([SMALL, SMALL.iloc[[0]]], ignore_index=True)
        self.assertEqual(data_quality(duplicated)['duplicate_ids'], 1)
        with_null = SMALL.copy()
        with_null.loc[0, 'country'] = None
        self.assertEqual(data_quality(with_null)['null_cells'], 1)
        bad_kind = SMALL.copy()
        bad_kind.loc[1, 'kind'] = 'port_scan'
        self.assertEqual(data_quality(bad_kind)['unknown_kinds'], 1)
        negative = SMALL.copy()
        negative.loc[2, 'ts'] = -1
        self.assertEqual(data_quality(negative)['negative_timestamps'], 1)
        for broken in (duplicated, with_null, bad_kind, negative):
            self.assertTrue(data_quality(broken)['problems'])

    def test_missing_columns_raise(self):
        with self.assertRaises(ValueError):
            data_quality(SMALL.drop(columns=['actor']))


class LabelAndSplitTests(unittest.TestCase):
    def labels(self, *rows):
        return pd.DataFrame(rows, columns=['actor', 'label', 'split'])

    def test_attach_labels(self):
        table = attach_labels(build_features(SMALL), self.labels(('a', 1, 'train'), ('b', 0, 'test')))
        self.assertEqual(table.loc['a', 'label'], 1)
        self.assertEqual(table.loc['b', 'split'], 'test')

    def test_duplicate_label_rows_fail_the_merge(self):
        with self.assertRaises(pd.errors.MergeError):
            attach_labels(build_features(SMALL), self.labels(('a', 1, 'train'), ('a', 0, 'train'), ('b', 0, 'test')))

    def test_unlabeled_actor_is_an_error(self):
        with self.assertRaises(ValueError):
            attach_labels(build_features(SMALL), self.labels(('a', 1, 'train')))

    def test_split_integrity(self):
        ordered = frame(('1', 'x', 1, 'login_success', 'IL', 'i', 'r'), ('2', 'y', 10, 'login_success', 'IL', 'i', 'r'),
                        ('3', 'z', 20, 'login_success', 'IL', 'i', 'r'))
        ordered['split'] = ['train', 'validation', 'test']
        check_split_integrity(ordered)
        overlapping = ordered.copy()
        overlapping.loc[1, 'ts'] = 0  # validation starts before train ends
        overlapping.loc[0, 'ts'] = 5
        with self.assertRaises(ValueError):
            check_split_integrity(overlapping)
        shared = ordered.copy()
        shared['actor'] = 'same'
        with self.assertRaises(ValueError):
            check_split_integrity(shared)
        missing = ordered.iloc[:2]
        with self.assertRaises(ValueError):
            check_split_integrity(missing)


class ThresholdTests(unittest.TestCase):
    def test_selects_the_f1_maximising_cutoff(self):
        self.assertAlmostEqual(select_threshold([0, 0, 1, 1], [0.1, 0.4, 0.35, 0.8]), 0.35)

    def test_perfectly_separable_scores_use_the_lowest_positive_score(self):
        self.assertEqual(select_threshold([0, 1], [0.2, 0.9]), 0.9)
        self.assertAlmostEqual(select_threshold([0, 0, 1, 1], [0.1, 0.2, 0.6, 0.8]), 0.6)

    def test_single_class_or_bad_shapes_are_errors(self):
        with self.assertRaises(ValueError):
            select_threshold([1, 1, 1], [0.1, 0.5, 0.9])
        with self.assertRaises(ValueError):
            select_threshold([0, 1], [0.1])

    def test_evaluate_matches_a_hand_computed_confusion_matrix(self):
        part = pd.DataFrame({'label': [1, 1, 0, 0]}, index=['a', 'b', 'c', 'd'])
        result = evaluate(part, np.array([0.9, 0.2, 0.8, 0.1]), 0.5)
        self.assertEqual((result['tp'], result['fp'], result['tn'], result['fn']), (1, 1, 1, 1))
        self.assertAlmostEqual(result['f1'], 0.5)
        self.assertAlmostEqual(result['roc_auc'], 0.75)


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.conn = connect(Path(tmp.name) / 'w.db')
        self.addCleanup(self.conn.close)
        create_schema(self.conn)
        self.events, self.labels = make_dataset(5, 8, 'train')

    def test_round_trip_and_idempotent_reload(self):
        first = load_events_to_warehouse(self.conn, self.events)
        self.assertEqual(first['inserted'], len(self.events))
        again = load_events_to_warehouse(self.conn, self.events)
        self.assertEqual((again['inserted'], again['unchanged']), (0, len(self.events)))
        frame_ = read_events(self.conn)
        self.assertEqual(len(frame_), len(self.events))
        self.assertEqual(set(frame_['actor']), {r['actor'] for r in self.labels})
        self.assertEqual(data_quality(frame_)['problems'], [])

    def test_sql_and_pandas_counts_reconcile_and_detect_tampering(self):
        load_events_to_warehouse(self.conn, self.events)
        table = build_features(read_events(self.conn))
        self.assertEqual(reconcile_with_sql(self.conn, table), [])
        table.iloc[0, table.columns.get_loc('n_events')] += 1
        self.assertEqual(reconcile_with_sql(self.conn, table), [table.index[0]])

    def test_rejected_events_are_an_error(self):
        with self.assertRaises(ValueError):
            load_events_to_warehouse(self.conn, self.events, base_ts=0)  # 1970 timestamps are outside the valid range
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM fact_event').fetchone()[0], 0)

    def test_conflicting_stored_event_is_an_error(self):
        load_events_to_warehouse(self.conn, self.events)
        changed = [{**self.events[0], 'country': 'FR'}]
        with self.assertRaises(ValueError):
            load_events_to_warehouse(self.conn, changed)


class ExperimentTests(unittest.TestCase):
    SIZES = dict(train_episodes=100, validation_episodes=60, test_episodes=100)

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / 'run'
        cls.summary, cls.code = run(cls.out, **cls.SIZES)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_run_is_clean_and_writes_outputs(self):
        self.assertEqual(self.code, 0)
        self.assertEqual(self.summary['integrity_problems'], [])
        self.assertEqual(self.summary['sql_pandas_mismatches'], [])
        for name in ('summary.json', 'REPORT.md', 'telemetry_warehouse.db'):
            self.assertTrue((self.out / name).exists(), name)
        saved = json.loads((self.out / 'summary.json').read_text())
        self.assertEqual(saved['data_kind'], 'synthetic')
        self.assertIn('Limits', (self.out / 'REPORT.md').read_text())

    def test_supervised_model_beats_the_majority_baseline_on_test(self):
        supervised = self.summary['supervised']
        self.assertIn(supervised['selected_model'], ('logistic_regression', 'random_forest'))
        test, baseline = supervised['test'], supervised['majority_baseline_test']
        self.assertEqual(baseline['recall'], 0.0)
        self.assertEqual(baseline['f1'], 0.0)
        self.assertAlmostEqual(baseline['roc_auc'], 0.5)
        self.assertGreater(test['f1'], baseline['f1'])
        self.assertGreater(test['roc_auc'], 0.8)
        self.assertGreater(test['recall'], 0.5)
        self.assertEqual(test['actors'], self.SIZES['test_episodes'])
        self.assertEqual(test['positives'], self.SIZES['test_episodes'] // 4)

    def test_comparison_and_importance_are_reported(self):
        self.assertGreater(self.summary['isolation_forest_test']['roc_auc'], 0.0)
        names = [i['feature'] for i in self.summary['supervised']['validation_permutation_importance']]
        self.assertEqual(sorted(names), sorted(FEATURE_COLUMNS))

    def test_run_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            again, _ = run(Path(tmp) / 'again', **self.SIZES)
        self.assertEqual(again['supervised']['test'], self.summary['supervised']['test'])
        self.assertEqual(again['isolation_forest_test'], self.summary['isolation_forest_test'])

    def test_invalid_sizes_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in (0, 39, 271, True, 'x'):
                with self.assertRaises(ValueError):
                    run(Path(tmp) / 'bad', train_episodes=bad)


class CommandLineTests(unittest.TestCase):
    def test_cli_success(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as stdout:
            code = main(['--out', tmp, '--train-episodes', '60', '--validation-episodes', '40',
                         '--test-episodes', '60'])
            self.assertTrue((Path(tmp) / 'REPORT.md').exists())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())['integrity_problems'], [])

    def test_cli_rejects_invalid_arguments_with_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                main(['--out', tmp, '--test-episodes', '5'])
        self.assertEqual(caught.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
