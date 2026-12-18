"""pandas feature analysis and a supervised scikit-learn detector on the telemetry lab data.

Flow (all data is synthetic, produced by ``portfolio.telemetry.make_dataset``):

1. the events of the train, validation and test splits are loaded into the SQLite star
   schema of ``portfolio.log_warehouse`` (timestamps shifted onto 2026 calendar dates);
2. ``read_events`` reads them back into a DataFrame with ``pandas.read_sql_query``;
3. ``build_features`` builds one row per actor with ``groupby``/``pivot_table``/``join``;
4. ``attach_labels`` merges ground truth with a ``one_to_one`` merge check;
5. candidate scikit-learn ``Pipeline`` classifiers are fitted on the train split, one is
   selected on validation average precision, its decision threshold is chosen on the
   validation split only, and the test split is scored once;
6. the result is compared with a majority baseline and the existing IsolationForest
   protocol, and the SQL and pandas per-actor counts are reconciled.

The supervised model is a *new* addition: ``portfolio.telemetry`` keeps its rules and its
unsupervised baseline unchanged.
"""
from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from .common import provenance, write_json
from .log_warehouse.etl import create_schema, load, screen
from .sports_etl.warehouse import connect
from .telemetry import KINDS, features as telemetry_features, make_dataset
from .telemetry import scores as telemetry_scores

EVENT_COLUMNS = ('id', 'actor', 'ts', 'kind', 'country', 'source_ip', 'resource')
FEATURE_COLUMNS = tuple(f'n_{k}' for k in KINDS) + (
    'n_events', 'n_countries', 'n_ips', 'span_seconds', 'n_prod_secret_reads', 'max_failures_120s', 'failure_ratio')
SPLITS = ('train', 'validation', 'test')
SEEDS = {'train': 17, 'validation': 29, 'test': 43}  # same seeds as portfolio.telemetry.run
BASE_TS = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
FAILURE_WINDOW_SECONDS = 120
MIN_EPISODES, MAX_EPISODES = 40, 270  # the generator's split time ranges overlap above ~277 episodes

LIMITATIONS = [
    'Synthetic scenario generator: these scores do not measure real attack detection.',
    'Features are hand-designed from the same scenario families that generate the labels, so the supervised '
    'scores are optimistic compared with unseen attack behaviour.',
    'Authorized production maintenance (role change then secret read) is deliberately ambiguous without external '
    'context, so errors on those episodes are expected.',
    'One seed per split and a single test evaluation: there is no repeated-seed variance estimate.',
    'The decision threshold is chosen on a small validation split.',
    'Per-actor pandas loops are fine for this size; no scale or latency claim is made.',
]


# ---------------------------------------------------------------- warehouse <-> DataFrame

def load_events_to_warehouse(conn, events, base_ts=BASE_TS):
    """Load telemetry events through the log warehouse screen/load path.

    Raises ``ValueError`` when any record is rejected or conflicts with a stored row, so a
    silently shrunken dataset cannot reach the model.
    """
    shifted = [{**e, 'ts': e['ts'] + base_ts} for e in events]
    records = [(i, e, json.dumps(e, sort_keys=True)) for i, e in enumerate(shifted, 1)]
    batch = screen({'app_jsonl': records})
    if batch.rejected:
        raise ValueError(f'warehouse rejected {len(batch.rejected)} records: {batch.rejection_counts()}')
    stats = load(conn, batch)
    if stats['conflicts']:
        raise ValueError(f"{stats['conflicts']} events conflict with stored rows")
    return stats


EVENTS_SQL = (
    'SELECT f.event_id AS id, a.actor_id AS actor, f.ts AS ts, f.kind AS kind, f.country AS country, '
    'f.source_ip AS source_ip, f.resource AS resource FROM fact_event f '
    'JOIN dim_actor a ON a.actor_key = f.actor_key ORDER BY a.actor_id, f.ts, f.event_id')
ACTOR_COUNTS_SQL = (
    'SELECT a.actor_id, COUNT(*) FROM fact_event f JOIN dim_actor a ON a.actor_key = f.actor_key '
    'GROUP BY a.actor_id')


def read_events(conn):
    """Events of the warehouse as a DataFrame (``pandas.read_sql_query``)."""
    return pd.read_sql_query(EVENTS_SQL, conn)


def reconcile_with_sql(conn, features):
    """Actors whose SQL ``COUNT(*)`` differs from the pandas ``n_events`` (missing on either side included)."""
    sql_counts = {actor: int(n) for actor, n in conn.execute(ACTOR_COUNTS_SQL)}
    pandas_counts = {actor: int(n) for actor, n in features['n_events'].items()}
    return sorted(a for a in set(sql_counts) | set(pandas_counts) if sql_counts.get(a) != pandas_counts.get(a))


# ---------------------------------------------------------------- data quality and features

def data_quality(events):
    """Row-level quality summary of an events DataFrame; ``problems`` is empty when it is clean."""
    missing = [c for c in EVENT_COLUMNS if c not in events.columns]
    if missing:
        raise ValueError(f'missing columns: {missing}')
    result = {'rows': int(len(events)), 'actors': int(events['actor'].nunique()),
              'null_cells': int(events[list(EVENT_COLUMNS)].isna().sum().sum()),
              'duplicate_ids': int(events['id'].duplicated().sum()),
              'unknown_kinds': int((~events['kind'].isin(KINDS)).sum()),
              'negative_timestamps': int((events['ts'] < 0).sum())}
    result['problems'] = [f'{name}: {value}' for name, value in result.items()
                          if name in ('null_cells', 'duplicate_ids', 'unknown_kinds', 'negative_timestamps') and value]
    return result


def max_window_count(ts, mask, window=FAILURE_WINDOW_SECONDS):
    """Largest number of ``mask`` events in any half-open window ``(t - window, t]`` ending at an event."""
    ts, mask = np.asarray(ts), np.asarray(mask, dtype=bool)
    if ts.shape != mask.shape or ts.ndim != 1:
        raise ValueError('ts and mask must be one-dimensional and the same length')
    if window <= 0:
        raise ValueError('window must be positive')
    if ts.size == 0:
        return 0
    order = np.argsort(ts, kind='stable')
    ts, mask = ts[order], mask[order]
    cumulative = np.concatenate([[0], np.cumsum(mask)])
    right = np.searchsorted(ts, ts, side='right')
    left = np.searchsorted(ts, ts - window, side='right')
    return int((cumulative[right] - cumulative[left]).max())


def build_features(events):
    """One row per actor, indexed by actor id, with the columns of ``FEATURE_COLUMNS``."""
    missing = [c for c in EVENT_COLUMNS if c not in events.columns]
    if missing:
        raise ValueError(f'missing columns: {missing}')
    if events.empty:
        raise ValueError('no events')
    df = events.sort_values(['actor', 'ts', 'id'], kind='mergesort')
    counts = df.pivot_table(index='actor', columns='kind', values='id', aggfunc='count', fill_value=0)
    counts = counts.reindex(columns=list(KINDS), fill_value=0)
    counts.columns = [f'n_{k}' for k in counts.columns]
    grouped = df.groupby('actor', sort=True)
    summary = grouped.agg(n_events=('id', 'count'), n_countries=('country', 'nunique'),
                          n_ips=('source_ip', 'nunique'), first_ts=('ts', 'min'), last_ts=('ts', 'max'))
    summary['span_seconds'] = summary['last_ts'] - summary['first_ts']
    prod_flag = ((df['kind'] == 'secret_read') & (df['resource'] == 'k8s/prod')).astype(int)
    prod_secret = prod_flag.groupby(df['actor']).sum().rename('n_prod_secret_reads')
    burst = pd.Series({actor: max_window_count(g['ts'].to_numpy(), (g['kind'] == 'login_failure').to_numpy())
                       for actor, g in grouped}, name='max_failures_120s', dtype=float)
    table = counts.join(summary[['n_events', 'n_countries', 'n_ips', 'span_seconds']])
    table = table.join(prod_secret).join(burst)
    table['failure_ratio'] = table['n_login_failure'] / table['n_events']
    table = table[list(FEATURE_COLUMNS)].astype(float)
    table.index.name = 'actor'
    return table


def attach_labels(features, labels):
    """Merge ground-truth labels (columns ``actor``, ``label``, ``split``) onto the feature table.

    ``validate='one_to_one'`` makes duplicate label rows an error; actors without a label
    raise ``ValueError`` instead of silently becoming NaN rows.
    """
    merged = features.reset_index().merge(labels, on='actor', how='left', validate='one_to_one')
    unlabeled = merged.loc[merged['label'].isna(), 'actor'].tolist()
    if unlabeled:
        raise ValueError(f'{len(unlabeled)} actors have no label, e.g. {unlabeled[:3]}')
    merged['label'] = merged['label'].astype(int)
    return merged.set_index('actor')


def check_split_integrity(events):
    """Each actor belongs to one split and the splits' time ranges are strictly ordered."""
    if 'split' not in events.columns or events['split'].isna().any():
        raise ValueError('every event needs a split')
    shared = events.groupby('actor')['split'].nunique()
    if (shared > 1).any():
        raise ValueError(f'actors appear in more than one split: {shared[shared > 1].index.tolist()[:3]}')
    ranges = events.groupby('split')['ts'].agg(['min', 'max'])
    missing = [s for s in SPLITS if s not in ranges.index]
    if missing:
        raise ValueError(f'missing splits: {missing}')
    for earlier, later in zip(SPLITS, SPLITS[1:]):
        if ranges.loc[earlier, 'max'] >= ranges.loc[later, 'min']:
            raise ValueError(f'{earlier} and {later} overlap in time')


# ---------------------------------------------------------------- modelling

def candidate_models(seed):
    return {
        'logistic_regression': Pipeline([('scale', StandardScaler()),
                                         ('clf', LogisticRegression(max_iter=1000, class_weight='balanced',
                                                                    random_state=seed))]),
        'random_forest': Pipeline([('clf', RandomForestClassifier(n_estimators=200, min_samples_leaf=2,
                                                                   class_weight='balanced', random_state=seed,
                                                                   n_jobs=1))]),
    }


def select_threshold(y, scores):
    """Score cutoff maximising F1 (ties go to the higher cutoff); ``score >= cutoff`` is positive."""
    y, scores = np.asarray(y, dtype=int), np.asarray(scores, dtype=float)
    if y.shape != scores.shape or y.ndim != 1:
        raise ValueError('y and scores must be one-dimensional and the same length')
    if set(np.unique(y).tolist()) != {0, 1}:
        raise ValueError('threshold selection needs both classes in the validation split')
    best = max(np.unique(scores), key=lambda t: (f1_score(y, (scores >= t).astype(int), zero_division=0), t))
    return float(best)


def evaluate(part, scores, threshold):
    """Binary metrics of ``scores >= threshold`` on a labelled part, via ``telemetry.scores``."""
    labels = [{'actor': actor, 'label': int(label)} for actor, label in zip(part.index, part['label'])]
    positive = {actor for actor, score in zip(part.index, scores) if score >= threshold}
    result = telemetry_scores(labels, positive)
    result.update({'roc_auc': float(roc_auc_score(part['label'], scores)),
                   'average_precision': float(average_precision_score(part['label'], scores)),
                   'threshold': float(threshold), 'actors': int(len(part)), 'positives': int(part['label'].sum())})
    return result


def supervised_experiment(table, seed=7):
    """Fit on train, select model and threshold on validation, score test once."""
    parts = {name: table[table['split'] == name] for name in SPLITS}
    empty = [name for name, part in parts.items() if part.empty]
    if empty:
        raise ValueError(f'empty splits: {empty}')
    columns = list(FEATURE_COLUMNS)
    x = {name: part[columns].to_numpy() for name, part in parts.items()}
    y = {name: part['label'].to_numpy() for name, part in parts.items()}
    fitted, validation = {}, {}
    for name, model in sorted(candidate_models(seed).items()):
        model.fit(x['train'], y['train'])
        score = model.predict_proba(x['validation'])[:, 1]
        fitted[name] = model
        validation[name] = {'average_precision': float(average_precision_score(y['validation'], score)),
                            'roc_auc': float(roc_auc_score(y['validation'], score))}
    selected = max(sorted(fitted), key=lambda n: validation[n]['average_precision'])
    model = fitted[selected]
    threshold = select_threshold(y['validation'], model.predict_proba(x['validation'])[:, 1])
    test_scores = model.predict_proba(x['test'])[:, 1]
    importance = permutation_importance(model, x['validation'], y['validation'], scoring='average_precision',
                                        n_repeats=10, random_state=seed, n_jobs=1)
    ranked = sorted(zip(columns, importance.importances_mean), key=lambda item: (-item[1], item[0]))
    majority = DummyClassifier(strategy='most_frequent').fit(x['train'], y['train'])
    baseline = evaluate(parts['test'], majority.predict(x['test']).astype(float), 0.5)
    return {'selected_model': selected, 'validation': validation, 'selected_threshold': threshold,
            'test': evaluate(parts['test'], test_scores, threshold), 'majority_baseline_test': baseline,
            'test_by_scenario': flagged_by_scenario(parts['test'], test_scores, threshold),
            'validation_permutation_importance': [{'feature': f, 'mean_decrease': float(v)} for f, v in ranked]}


def flagged_by_scenario(part, scores, threshold):
    """``{scenario: {'actors', 'flagged'}}`` for a labelled part: how many actors of each scenario score >= threshold.

    For attack scenarios ``flagged`` counts detections; for ``benign`` it counts false positives.
    Returns an empty dict when the part has no ``scenario`` column.
    """
    if 'scenario' not in part.columns:
        return {}
    if len(part) != len(scores):
        raise ValueError('scores must have one value per actor')
    flagged = pd.Series(np.asarray(scores, dtype=float) >= threshold, index=part.index)
    return {str(name): {'actors': int(group.size), 'flagged': int(group.sum())}
            for name, group in flagged.groupby(part['scenario'])}


def insights(summary):
    """Findings and recommendations built from numbers already present in ``summary``.

    The last recommendation (repeat over several seeds) is fixed text and is always appended.
    """
    supervised, forest = summary['supervised'], summary['isolation_forest_test']
    test, majority = supervised['test'], supervised['majority_baseline_test']
    scenarios = supervised.get('test_by_scenario', {})
    findings = [f"On the held-out test split {supervised['selected_model']} reaches F1 {test['f1']:.3f} "
                f"(ROC-AUC {test['roc_auc']:.3f}); Isolation Forest reaches F1 {forest['f1']:.3f} and the "
                f"majority baseline F1 {majority['f1']:.3f}."]
    ranked = supervised['validation_permutation_importance']
    if ranked and ranked[0]['mean_decrease'] > 0:
        findings.append(f"The largest validation permutation importance belongs to {ranked[0]['feature']} "
                        f"({ranked[0]['mean_decrease']:.4f}).")
    missed = {name: v for name, v in scenarios.items() if name != 'benign' and v['flagged'] < v['actors']}
    for name in sorted(missed):
        findings.append(f"Scenario {name}: {missed[name]['flagged']} of {missed[name]['actors']} actors flagged.")
    benign = scenarios.get('benign')
    if benign and benign['flagged']:
        findings.append(f"{benign['flagged']} of {benign['actors']} benign actors were flagged (false positives).")
    problems = summary['integrity_problems']
    findings.append('The data-quality and SQL/pandas reconciliation checks found no problems.' if not problems
                    else 'Integrity problems were found: ' + '; '.join(problems) + '.')
    recommendations = []
    if problems:
        recommendations.append('Resolve the integrity problems before using any score from this run.')
    if test['f1'] <= forest['f1']:
        recommendations.append('The supervised model does not beat Isolation Forest on test F1: keep the '
                               'unsupervised baseline in the comparison and do not replace it on this evidence.')
    else:
        recommendations.append('Keep the supervised model as the candidate and the Isolation Forest as the '
                               'reference baseline in later comparisons.')
    if missed:
        recommendations.append('Inspect the missed actors of the scenarios listed above and design features '
                               'that describe them before retraining.')
    if benign and benign['flagged']:
        recommendations.append('Add external context (for example change tickets) so authorized maintenance can '
                               'be separated from escalation; the current features cannot.')
    recommendations.append('Repeat the experiment over several seeds before relying on any score difference: '
                           'this run uses one seed per split.')
    return {'findings': findings, 'recommendations': recommendations}


def isolation_forest_baseline(raw, table, seed=7):
    """The telemetry lab's unsupervised protocol: fit on benign train actors, cutoff from validation."""
    parts = {name: table[table['split'] == name] for name in SPLITS}
    x = {name: telemetry_features(raw[name][0], list(part.index)) for name, part in parts.items()}
    benign = parts['train']['label'].to_numpy() == 0
    forest = IsolationForest(n_estimators=100, random_state=seed, contamination='auto', n_jobs=1)
    forest.fit(x['train'][benign])
    cutoff = select_threshold(parts['validation']['label'].to_numpy(), -forest.score_samples(x['validation']))
    return evaluate(parts['test'], -forest.score_samples(x['test']), cutoff)


# ---------------------------------------------------------------- orchestration and report

def render(summary):
    test = summary['supervised']['test']
    rows = [('Supervised ' + summary['supervised']['selected_model'], test),
            ('Isolation Forest (existing protocol)', summary['isolation_forest_test']),
            ('Majority baseline', summary['supervised']['majority_baseline_test'])]
    lines = ['# pandas Feature Analysis and Supervised Detector', '', 'Data: **synthetic** (telemetry lab generator).', '',
             '## Held-out test split', '',
             '| Model | Precision | Recall | F1 | False-positive rate | ROC-AUC |', '|---|---:|---:|---:|---:|---:|']
    for name, r in rows:
        lines.append(f"| {name} | {r['precision']:.2%} | {r['recall']:.2%} | {r['f1']:.3f} | "
                     f"{r['false_positive_rate']:.2%} | {r['roc_auc']:.3f} |")
    lines += ['', 'The threshold of each model was chosen on the validation split only.', '',
              '## Candidate models on validation', '', '| Model | Average precision | ROC-AUC |', '|---|---:|---:|']
    for name, r in summary['supervised']['validation'].items():
        lines.append(f"| {name} | {r['average_precision']:.3f} | {r['roc_auc']:.3f} |")
    lines += ['', '## Features that matter most (validation permutation importance)', '',
              '| Feature | Mean decrease in average precision |', '|---|---:|']
    for item in summary['supervised']['validation_permutation_importance'][:6]:
        lines.append(f"| {item['feature']} | {item['mean_decrease']:.4f} |")
    quality = summary['data_quality']
    lines += ['', '## Data quality', '',
              f"Rows: {quality['rows']}. Actors: {quality['actors']}. Problems: {quality['problems'] or 'none'}. "
              f"SQL/pandas count mismatches: {len(summary['sql_pandas_mismatches'])}.", '']
    if 'insights' in summary:
        lines += ['## Findings and recommendations', '', '### Findings', '']
        lines += ['- ' + item for item in summary['insights']['findings']]
        lines += ['', '### Recommendations', '']
        lines += ['- ' + item for item in summary['insights']['recommendations']] + ['']
    lines += ['## Limits', '']
    return '\n'.join(lines + ['- ' + item for item in summary['limitations']]) + '\n'


def run(out, train_episodes=240, validation_episodes=120, test_episodes=240, seed=7):
    """Run the whole analysis into ``out`` and return ``(summary, exit_code)``."""
    sizes = {'train': train_episodes, 'validation': validation_episodes, 'test': test_episodes}
    for name, size in sizes.items():
        if isinstance(size, bool) or not isinstance(size, int) or not MIN_EPISODES <= size <= MAX_EPISODES:
            raise ValueError(f'{name} episodes must be an integer in [{MIN_EPISODES}, {MAX_EPISODES}]')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = {name: make_dataset(SEEDS[name], sizes[name], name) for name in SPLITS}
    labels = pd.DataFrame([{'actor': r['actor'], 'label': r['label'], 'scenario': r['scenario'], 'split': name}
                           for name in SPLITS for r in raw[name][1]])
    db_path = out / 'telemetry_warehouse.db'
    db_path.unlink(missing_ok=True)  # this run's own output; the load is rebuilt from the seeded data
    conn = connect(db_path)
    try:
        create_schema(conn)
        stats = load_events_to_warehouse(conn, [e for name in SPLITS for e in raw[name][0]])
        events = read_events(conn)
        events['split'] = events['actor'].map(dict(zip(labels['actor'], labels['split'])))
        check_split_integrity(events)
        quality = data_quality(events)
        table = attach_labels(build_features(events), labels)
        mismatches = reconcile_with_sql(conn, table)
    finally:
        conn.close()
    supervised = supervised_experiment(table, seed)
    forest = isolation_forest_baseline(raw, table, seed)
    problems = list(quality['problems'])
    if mismatches:
        problems.append(f'{len(mismatches)} actors differ between SQL and pandas counts')
    summary = {'experiment': 'pandas-supervised-telemetry-v1', 'data_kind': 'synthetic', 'provenance': provenance(),
               'episodes': sizes, 'warehouse_load': stats, 'data_quality': quality,
               'sql_pandas_mismatches': mismatches, 'feature_columns': list(FEATURE_COLUMNS),
               'supervised': supervised, 'isolation_forest_test': forest, 'integrity_problems': problems,
               'limitations': LIMITATIONS}
    summary['insights'] = insights(summary)
    write_json(out / 'summary.json', summary)
    (out / 'REPORT.md').write_text(render(summary), encoding='utf-8')
    return summary, 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m portfolio.pandas_analysis', description=__doc__.split('\n')[0])
    parser.add_argument('--out', required=True, help='output directory (telemetry_warehouse.db is rebuilt there)')
    parser.add_argument('--train-episodes', type=int, default=240)
    parser.add_argument('--validation-episodes', type=int, default=120)
    parser.add_argument('--test-episodes', type=int, default=240)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args(argv)
    try:
        summary, code = run(args.out, args.train_episodes, args.validation_episodes, args.test_episodes, args.seed)
    except ValueError as error:
        parser.error(str(error))
    test = summary['supervised']['test']
    print(json.dumps({'selected_model': summary['supervised']['selected_model'], 'test_f1': test['f1'],
                      'test_roc_auc': test['roc_auc'], 'integrity_problems': summary['integrity_problems']}),
          flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
