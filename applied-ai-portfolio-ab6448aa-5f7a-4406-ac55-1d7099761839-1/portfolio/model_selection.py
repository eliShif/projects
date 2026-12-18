"""Hyperparameter search with cross-validation for supervised detectors on the telemetry lab data.

This module extends ``portfolio.pandas_analysis`` without changing it. It reuses the warehouse
round trip, the pandas feature table, the validation-only threshold rule and the IsolationForest
protocol, and adds:

1. a small hyperparameter grid over logistic regression and gradient boosting;
2. stratified k-fold cross-validation of every configuration on the *train split only*;
3. selection of one configuration by validation average precision (ties go to the higher
   cross-validation mean, then to the name), threshold choice on validation, one test scoring;
4. a comparison with the majority baseline and the IsolationForest protocol, and a report.

All data is synthetic (``portfolio.telemetry.make_dataset``).
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from .common import provenance, write_json
from .log_warehouse.etl import create_schema
from .pandas_analysis import (
    FEATURE_COLUMNS, MAX_EPISODES, MIN_EPISODES, SEEDS, SPLITS, attach_labels, build_features,
    check_split_integrity, data_quality, evaluate, isolation_forest_baseline, load_events_to_warehouse,
    read_events, reconcile_with_sql, select_threshold)
from .sports_etl.warehouse import connect
from .telemetry import make_dataset

GRID = {
    'logistic_regression': [{'C': 0.1}, {'C': 1.0}, {'C': 10.0}],
    'gradient_boosting': [{'n_estimators': 50, 'max_depth': 2}, {'n_estimators': 100, 'max_depth': 3}],
}
DEFAULT_FOLDS = 5

LIMITATIONS = [
    'Synthetic scenario generator: these scores do not measure real attack detection.',
    'The grid is small (5 configurations). Selecting the best of several configurations on a small validation '
    'split can overfit that split, so the validation score of the selected configuration is optimistic.',
    'Cross-validation uses stratified shuffled folds over the train actors (one row per actor). It is not '
    'time-ordered; the time-ordered protocol is the train, validation and test split.',
    'Features are hand-designed from the scenario families that generate the labels.',
    'One seed per split and a single test evaluation: there is no repeated-seed variance estimate.',
    'No scale, latency or production-monitoring claim is made.',
]


def build_model(name, params, seed):
    """A fresh, unfitted scikit-learn ``Pipeline`` for ``name`` with exactly the parameters in ``params``."""
    if name not in GRID:
        raise ValueError(f'unknown model {name!r}; expected one of {sorted(GRID)}')
    allowed = set().union(*(p.keys() for p in GRID[name]))
    if set(params) != allowed:
        raise ValueError(f'{name} needs exactly the parameters {sorted(allowed)}, got {sorted(params)}')
    if name == 'logistic_regression':
        return Pipeline([('scale', StandardScaler()),
                         ('clf', LogisticRegression(C=params['C'], max_iter=1000, class_weight='balanced',
                                                    random_state=seed))])
    return Pipeline([('clf', GradientBoostingClassifier(n_estimators=params['n_estimators'],
                                                        max_depth=params['max_depth'], random_state=seed))])


def cv_average_precision(name, params, x, y, seed, folds=DEFAULT_FOLDS):
    """Mean and standard deviation of average precision over stratified folds of ``(x, y)``."""
    if isinstance(folds, bool) or not isinstance(folds, int) or folds < 2:
        raise ValueError('folds must be an integer of at least 2')
    y = np.asarray(y, dtype=int)
    x = np.asarray(x, dtype=float)
    if x.ndim != 2 or len(x) != len(y):
        raise ValueError('x must be two-dimensional with one row per label')
    counts = np.bincount(y, minlength=2)
    if counts.min() < folds:
        raise ValueError(f'every class needs at least {folds} rows for {folds} folds, got {counts.tolist()}')
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    scores = cross_val_score(build_model(name, params, seed), x, y, cv=cv, scoring='average_precision')
    return {'mean': float(scores.mean()), 'std': float(scores.std()), 'folds': folds}


def tune(table, seed=7, folds=DEFAULT_FOLDS):
    """Cross-validate on train, select on validation, choose the threshold on validation, score test once.

    ``table`` is the labelled feature table of ``pandas_analysis.attach_labels`` with a ``split`` column.
    """
    missing = [c for c in (*FEATURE_COLUMNS, 'label', 'split') if c not in table.columns]
    if missing:
        raise ValueError(f'missing columns: {missing}')
    parts = {name: table[table['split'] == name] for name in SPLITS}
    empty = [name for name, part in parts.items() if part.empty]
    if empty:
        raise ValueError(f'empty splits: {empty}')
    columns = list(FEATURE_COLUMNS)
    x = {name: part[columns].to_numpy() for name, part in parts.items()}
    y = {name: part['label'].to_numpy() for name, part in parts.items()}
    trials, fitted = [], {}
    for name in sorted(GRID):
        for params in GRID[name]:
            cv = cv_average_precision(name, params, x['train'], y['train'], seed, folds)
            model = build_model(name, params, seed).fit(x['train'], y['train'])
            score = model.predict_proba(x['validation'])[:, 1]
            key = (name, json.dumps(params, sort_keys=True))
            fitted[key] = model
            trials.append({'model': name, 'params': params, 'cv_average_precision_mean': cv['mean'],
                           'cv_average_precision_std': cv['std'],
                           'validation_average_precision': float(average_precision_score(y['validation'], score)),
                           'validation_roc_auc': float(roc_auc_score(y['validation'], score))})
    best = min(trials, key=lambda t: (-t['validation_average_precision'], -t['cv_average_precision_mean'],
                                      t['model'], json.dumps(t['params'], sort_keys=True)))
    model = fitted[(best['model'], json.dumps(best['params'], sort_keys=True))]
    threshold = select_threshold(y['validation'], model.predict_proba(x['validation'])[:, 1])
    test_scores = model.predict_proba(x['test'])[:, 1]  # the only call that touches the test features
    majority = DummyClassifier(strategy='most_frequent').fit(x['train'], y['train'])
    return {'trials': trials, 'selected': {'model': best['model'], 'params': best['params']},
            'selected_threshold': threshold,
            'cv_minus_validation_average_precision': best['cv_average_precision_mean']
            - best['validation_average_precision'],
            'test': evaluate(parts['test'], test_scores, threshold),
            'majority_baseline_test': evaluate(parts['test'], majority.predict(x['test']).astype(float), 0.5)}


def prepare(out, sizes):
    """Warehouse round trip and labelled feature table; returns ``(table, raw, problems)``."""
    raw = {name: make_dataset(SEEDS[name], sizes[name], name) for name in SPLITS}
    labels = pd.DataFrame([{'actor': r['actor'], 'label': r['label'], 'scenario': r['scenario'], 'split': name}
                           for name in SPLITS for r in raw[name][1]])
    db_path = Path(out) / 'model_selection_warehouse.db'
    db_path.unlink(missing_ok=True)  # this run's own output
    conn = connect(db_path)
    try:
        create_schema(conn)
        load_events_to_warehouse(conn, [e for name in SPLITS for e in raw[name][0]])
        events = read_events(conn)
        events['split'] = events['actor'].map(dict(zip(labels['actor'], labels['split'])))
        check_split_integrity(events)
        quality = data_quality(events)
        table = attach_labels(build_features(events), labels)
        mismatches = reconcile_with_sql(conn, table)
    finally:
        conn.close()
    problems = list(quality['problems'])
    if mismatches:
        problems.append(f'{len(mismatches)} actors differ between SQL and pandas counts')
    return table, raw, problems


def render(summary):
    selected = summary['tuning']['selected']
    test = summary['tuning']['test']
    lines = ['# Hyperparameter search with cross-validation', '', 'Data: **synthetic** (telemetry lab generator).', '',
             f"Selected on validation average precision: **{selected['model']}** {selected['params']}.", '',
             '## Configurations', '',
             '| Model | Parameters | CV AP (train) mean | CV AP std | Validation AP | Validation ROC-AUC |',
             '|---|---|---:|---:|---:|---:|']
    for t in summary['tuning']['trials']:
        lines.append(f"| {t['model']} | {t['params']} | {t['cv_average_precision_mean']:.3f} | "
                     f"{t['cv_average_precision_std']:.3f} | {t['validation_average_precision']:.3f} | "
                     f"{t['validation_roc_auc']:.3f} |")
    rows = [('Selected ' + selected['model'], test),
            ('Isolation Forest (existing protocol)', summary['isolation_forest_test']),
            ('Majority baseline', summary['tuning']['majority_baseline_test'])]
    lines += ['', '## Held-out test split', '',
              '| Model | Precision | Recall | F1 | False-positive rate | ROC-AUC |', '|---|---:|---:|---:|---:|---:|']
    for name, r in rows:
        lines.append(f"| {name} | {r['precision']:.2%} | {r['recall']:.2%} | {r['f1']:.3f} | "
                     f"{r['false_positive_rate']:.2%} | {r['roc_auc']:.3f} |")
    gap = summary['tuning']['cv_minus_validation_average_precision']
    lines += ['', f"Cross-validation mean minus validation average precision for the selected configuration: "
                  f"{gap:+.3f}. The threshold was chosen on the validation split only.", '',
              f"Integrity problems: {summary['integrity_problems'] or 'none'}.", '', '## Limits', '']
    return '\n'.join(lines + ['- ' + item for item in summary['limitations']]) + '\n'


def run(out, train_episodes=120, validation_episodes=80, test_episodes=120, seed=7, folds=DEFAULT_FOLDS):
    """Run the search into ``out`` and return ``(summary, exit_code)``."""
    sizes = {'train': train_episodes, 'validation': validation_episodes, 'test': test_episodes}
    for name, size in sizes.items():
        if isinstance(size, bool) or not isinstance(size, int) or not MIN_EPISODES <= size <= MAX_EPISODES:
            raise ValueError(f'{name} episodes must be an integer in [{MIN_EPISODES}, {MAX_EPISODES}]')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    table, raw, problems = prepare(out, sizes)
    tuning = tune(table, seed, folds)
    forest = isolation_forest_baseline(raw, table, seed)
    summary = {'experiment': 'model-selection-telemetry-v1', 'data_kind': 'synthetic', 'provenance': provenance(),
               'episodes': sizes, 'folds': folds, 'grid': GRID, 'tuning': tuning, 'isolation_forest_test': forest,
               'integrity_problems': problems, 'limitations': LIMITATIONS}
    write_json(out / 'summary.json', summary)
    (out / 'REPORT.md').write_text(render(summary), encoding='utf-8')
    return summary, 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m portfolio.model_selection', description=__doc__.split('\n')[0])
    parser.add_argument('--out', required=True, help='output directory (model_selection_warehouse.db is rebuilt there)')
    parser.add_argument('--train-episodes', type=int, default=120)
    parser.add_argument('--validation-episodes', type=int, default=80)
    parser.add_argument('--test-episodes', type=int, default=120)
    parser.add_argument('--folds', type=int, default=DEFAULT_FOLDS)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args(argv)
    try:
        summary, code = run(args.out, args.train_episodes, args.validation_episodes, args.test_episodes,
                            args.seed, args.folds)
    except ValueError as error:
        parser.error(str(error))
    tuning = summary['tuning']
    print(json.dumps({'selected': tuning['selected'], 'test_f1': tuning['test']['f1'],
                      'test_roc_auc': tuning['test']['roc_auc'], 'integrity_problems': summary['integrity_problems']}),
          flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
