"""Statistical uncertainty of detector comparisons on the telemetry lab data.

``portfolio.pandas_analysis`` reports one test score per model. With a few dozen positive actors
such a score has wide sampling error, so a difference between two models may not be real. This
module adds, without changing the existing modules:

1. Wilson intervals for precision, recall and false-positive rate (``wilson_intervals``);
2. percentile-bootstrap intervals over actors for precision, recall, F1 and false-positive rate
   (``bootstrap_intervals``);
3. a paired bootstrap of the F1 difference between two detectors scored on the same actors
   (``paired_f1_difference``);
4. an exact McNemar test on the actors where exactly one detector is correct (``mcnemar_exact``);
5. a verdict that only calls a difference supported when the interval and the test agree
   (``verdict``), and a command that applies all of this to the supervised detector and the
   IsolationForest protocol (``run``).

The statistics functions need only NumPy and SciPy. The pipeline functions import pandas and
scikit-learn lazily, so the statistics can be used and tested without ``requirements-analysis.txt``.
All data is synthetic (``portfolio.telemetry.make_dataset``); the actor is the resampling unit
because the feature table has one row per actor.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
from scipy.stats import binomtest
from .common import provenance, wilson, write_json

MIN_DRAWS, MAX_DRAWS = 200, 20000
RATES = ('precision', 'recall', 'f1', 'false_positive_rate')
ALPHA = 0.05

LIMITATIONS = [
    'Synthetic scenario generator: intervals describe sampling error on this generated test split, not real attack '
    'detection or any business effect.',
    'The bootstrap resamples the fixed test actors only. The fitted models, the validation-chosen thresholds and the '
    'generator seed are not resampled, so training variance is not included.',
    'The test split is small (tens of positive actors), so intervals are wide; a percentile bootstrap can be too '
    'narrow for such sizes.',
    'Wilson intervals treat the actors counted in each rate as independent draws.',
    'Several rates and one pairwise test are reported without multiple-comparison correction.',
    'One seed per split: there is no repeated-seed variance estimate.',
    'No scale, latency or production-monitoring claim is made.',
]


# ---------------------------------------------------------------- input checks

def _binary(name, values, size=None):
    array = np.asarray(values)
    if array.ndim != 1 or array.size == 0:
        raise ValueError(f'{name} must be a non-empty one-dimensional array')
    if size is not None and array.size != size:
        raise ValueError(f'{name} must have {size} values, got {array.size}')
    if array.dtype == bool:
        array = array.astype(int)
    if not np.isin(array, (0, 1)).all():
        raise ValueError(f'{name} must contain only 0 and 1')
    return array.astype(int)


def _labels(y):
    y = _binary('y', y)
    if y.min() == y.max():
        raise ValueError('y needs both classes')
    return y


def _check_draws(draws):
    if isinstance(draws, bool) or not isinstance(draws, int) or not MIN_DRAWS <= draws <= MAX_DRAWS:
        raise ValueError(f'draws must be an integer in [{MIN_DRAWS}, {MAX_DRAWS}]')


# ---------------------------------------------------------------- counts and rates

def _counts(y, pred, idx=None):
    """``(tp, fp, fn, tn)``; ``idx`` selects bootstrap samples along a new leading axis."""
    if idx is not None:
        y, pred = y[idx], pred[idx]
    return ((y * pred).sum(-1), ((1 - y) * pred).sum(-1), (y * (1 - pred)).sum(-1),
            ((1 - y) * (1 - pred)).sum(-1))


def _rates(tp, fp, fn, tn):
    """Rates as float arrays; undefined ratios are NaN, except F1 which is 0 (``zero_division=0``)."""
    tp, fp, fn, tn = (np.asarray(v, dtype=float) for v in (tp, fp, fn, tn))
    with np.errstate(divide='ignore', invalid='ignore'):
        return {'precision': np.where(tp + fp > 0, tp / (tp + fp), np.nan),
                'recall': np.where(tp + fn > 0, tp / (tp + fn), np.nan),
                'f1': np.where(2 * tp + fp + fn > 0, 2 * tp / (2 * tp + fp + fn), 0.0),
                'false_positive_rate': np.where(fp + tn > 0, fp / (fp + tn), np.nan)}


def predictions(scores, threshold):
    """Binary predictions ``score >= threshold`` as 0/1 integers."""
    scores = np.asarray(scores, dtype=float)
    if scores.ndim != 1 or scores.size == 0 or not np.isfinite(scores).all():
        raise ValueError('scores must be a non-empty one-dimensional array of finite numbers')
    return (scores >= float(threshold)).astype(int)


# ---------------------------------------------------------------- intervals

def wilson_intervals(y, pred):
    """Wilson 95% intervals for precision, recall and false-positive rate; ``None`` when the denominator is 0."""
    y = _labels(y)
    pred = _binary('pred', pred, y.size)
    tp, fp, fn, tn = (int(v) for v in _counts(y, pred))
    parts = {'precision': (tp, tp + fp), 'recall': (tp, tp + fn), 'false_positive_rate': (fp, fp + tn)}
    return {name: {'successes': s, 'total': t, 'estimate': s / t if t else None,
                   'ci95': wilson(s, t) if t else None} for name, (s, t) in parts.items()}


def bootstrap_intervals(y, pred, draws=2000, seed=11):
    """Percentile-bootstrap 95% intervals over actors for ``RATES``.

    A resample in which a rate is undefined (for example precision without any predicted positive)
    is left out of that rate's interval and counted in ``undefined_draws``.
    """
    y = _labels(y)
    pred = _binary('pred', pred, y.size)
    _check_draws(draws)
    idx = np.random.default_rng(seed).integers(0, y.size, (draws, y.size))
    boot = _rates(*_counts(y, pred, idx))
    point = _rates(*_counts(y, pred))
    result = {}
    for name in RATES:
        sample = boot[name]
        valid = sample[~np.isnan(sample)]
        estimate = float(point[name])
        result[name] = {'estimate': None if np.isnan(estimate) else estimate,
                        'ci95': np.quantile(valid, [0.025, 0.975]).tolist() if valid.size else None,
                        'undefined_draws': int(sample.size - valid.size)}
    return result


def paired_f1_difference(y, pred_a, pred_b, draws=2000, seed=11):
    """Paired bootstrap of ``F1(a) - F1(b)``: both detectors are scored on the same resampled actors."""
    y = _labels(y)
    pred_a, pred_b = _binary('pred_a', pred_a, y.size), _binary('pred_b', pred_b, y.size)
    _check_draws(draws)
    idx = np.random.default_rng(seed).integers(0, y.size, (draws, y.size))
    diff = _rates(*_counts(y, pred_a, idx))['f1'] - _rates(*_counts(y, pred_b, idx))['f1']
    point = float(_rates(*_counts(y, pred_a))['f1'] - _rates(*_counts(y, pred_b))['f1'])
    return {'f1_difference': point, 'ci95': np.quantile(diff, [0.025, 0.975]).tolist(),
            'share_of_draws_a_higher': float((diff > 0).mean()), 'draws': draws, 'unit': 'actor'}


def mcnemar_exact(y, pred_a, pred_b):
    """Exact two-sided McNemar test on the actors where exactly one detector is correct."""
    y = _labels(y)
    pred_a, pred_b = _binary('pred_a', pred_a, y.size), _binary('pred_b', pred_b, y.size)
    a_ok, b_ok = pred_a == y, pred_b == y
    only_a, only_b = int((a_ok & ~b_ok).sum()), int((~a_ok & b_ok).sum())
    discordant = only_a + only_b
    p_value = 1.0 if discordant == 0 else float(binomtest(only_a, discordant, 0.5).pvalue)
    return {'only_a_correct': only_a, 'only_b_correct': only_b, 'p_value': p_value}


def verdict(name_a, name_b, paired, mcnemar, alpha=ALPHA):
    """Classify a comparison as ``supported``, ``mixed`` or ``not_distinguishable``.

    ``supported`` needs the paired bootstrap interval to exclude 0 and the McNemar test to be below
    ``alpha`` with the same direction. Evidence from only one of the two is ``mixed``.
    """
    if not 0 < alpha < 1:
        raise ValueError('alpha must be in (0, 1)')
    low, high = paired['ci95']
    interval_winner = name_a if low > 0 else name_b if high < 0 else None
    test_winner = None
    if mcnemar['p_value'] < alpha and mcnemar['only_a_correct'] != mcnemar['only_b_correct']:
        test_winner = name_a if mcnemar['only_a_correct'] > mcnemar['only_b_correct'] else name_b
    if interval_winner and interval_winner == test_winner:
        status = 'supported'
        text = (f'{interval_winner} is better on this test split: the F1 difference interval excludes 0 and the '
                f"McNemar p-value is {mcnemar['p_value']:.4f}.")
    elif interval_winner or test_winner:
        status = 'mixed'
        text = ('Only one of the two checks favours a detector '
                f"(interval winner: {interval_winner or 'none'}, McNemar winner: {test_winner or 'none'}); "
                'treat the difference as unconfirmed.')
    else:
        status = 'not_distinguishable'
        text = (f"The F1 difference interval [{low:.3f}, {high:.3f}] includes 0 and the McNemar p-value is "
                f"{mcnemar['p_value']:.4f}: {name_a} and {name_b} are not distinguishable on this test split.")
    return {'status': status, 'text': text, 'alpha': alpha}


def compare(y, pred_a, pred_b, name_a='a', name_b='b', draws=2000, seed=11):
    """Intervals for each detector plus the paired difference, the exact test and the verdict."""
    y = _labels(y)
    pred_a, pred_b = _binary('pred_a', pred_a, y.size), _binary('pred_b', pred_b, y.size)
    if name_a == name_b:
        raise ValueError('detector names must differ')
    paired = paired_f1_difference(y, pred_a, pred_b, draws, seed)
    test = mcnemar_exact(y, pred_a, pred_b)
    return {'actors': int(y.size), 'positives': int(y.sum()),
            name_a: {'wilson': wilson_intervals(y, pred_a), 'bootstrap': bootstrap_intervals(y, pred_a, draws, seed)},
            name_b: {'wilson': wilson_intervals(y, pred_b), 'bootstrap': bootstrap_intervals(y, pred_b, draws, seed)},
            'paired_f1_difference': paired, 'mcnemar': test, 'verdict': verdict(name_a, name_b, paired, test),
            'detectors': {'a': name_a, 'b': name_b}}


# ---------------------------------------------------------------- pipeline on the telemetry data

def fit_selected(table, seed=7):
    """Fit the candidates on train, select by validation average precision, return test scores.

    The selection and threshold rules are those of ``pandas_analysis.supervised_experiment``.
    """
    from sklearn.metrics import average_precision_score
    from .pandas_analysis import FEATURE_COLUMNS, SPLITS, candidate_models, select_threshold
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
        fitted[name] = model
        validation[name] = float(average_precision_score(y['validation'], model.predict_proba(x['validation'])[:, 1]))
    selected = max(sorted(fitted), key=lambda n: validation[n])
    model = fitted[selected]
    threshold = select_threshold(y['validation'], model.predict_proba(x['validation'])[:, 1])
    return {'model': selected, 'threshold': threshold, 'test_scores': model.predict_proba(x['test'])[:, 1]}


def isolation_scores(raw, table, seed=7):
    """Test scores and validation cutoff of the telemetry lab's IsolationForest protocol."""
    from sklearn.ensemble import IsolationForest
    from .pandas_analysis import SPLITS, select_threshold
    from .telemetry import features as telemetry_features
    parts = {name: table[table['split'] == name] for name in SPLITS}
    x = {name: telemetry_features(raw[name][0], list(part.index)) for name, part in parts.items()}
    benign = parts['train']['label'].to_numpy() == 0
    forest = IsolationForest(n_estimators=100, random_state=seed, contamination='auto', n_jobs=1)
    forest.fit(x['train'][benign])
    cutoff = select_threshold(parts['validation']['label'].to_numpy(), -forest.score_samples(x['validation']))
    return {'threshold': cutoff, 'test_scores': -forest.score_samples(x['test'])}


def _interval(item):
    if item['estimate'] is None or item['ci95'] is None:
        return 'undefined'
    return f"{item['estimate']:.3f} [{item['ci95'][0]:.3f}, {item['ci95'][1]:.3f}]"


def render(summary):
    comparison = summary['comparison']
    names = comparison['detectors']
    lines = ['# Statistical uncertainty of the detector comparison', '',
             'Data: **synthetic** (telemetry lab generator).', '',
             f"Test actors: {comparison['actors']} ({comparison['positives']} positive). Bootstrap draws: "
             f"{summary['draws']}; resampling unit: actor.", '',
             '## Percentile-bootstrap 95% intervals', '', '| Detector | Precision | Recall | F1 | False-positive rate |',
             '|---|---|---|---|---|']
    for key in ('a', 'b'):
        name = names[key]
        boot = comparison[name]['bootstrap']
        lines.append(f'| {name} | ' + ' | '.join(_interval(boot[r]) for r in RATES) + ' |')
    lines += ['', '## Wilson 95% intervals', '', '| Detector | Precision | Recall | False-positive rate |', '|---|---|---|---|']
    for key in ('a', 'b'):
        name = names[key]
        w = comparison[name]['wilson']
        lines.append(f'| {name} | ' + ' | '.join(_interval(w[r]) for r in ('precision', 'recall', 'false_positive_rate'))
                     + ' |')
    paired, test = comparison['paired_f1_difference'], comparison['mcnemar']
    lines += ['', f"## {names['a']} against {names['b']}", '',
              f"- F1 difference ({names['a']} minus {names['b']}): {paired['f1_difference']:+.3f}, 95% interval "
              f"[{paired['ci95'][0]:+.3f}, {paired['ci95'][1]:+.3f}]; {names['a']} was higher in "
              f"{paired['share_of_draws_a_higher']:.1%} of the draws.",
              f"- Exact McNemar test: only {names['a']} correct on {test['only_a_correct']} actors, only {names['b']} "
              f"correct on {test['only_b_correct']}; p = {test['p_value']:.4f}.",
              f"- Verdict (`{comparison['verdict']['status']}`): {comparison['verdict']['text']}", '',
              f"Integrity problems: {summary['integrity_problems'] or 'none'}.", '', '## Limits', '']
    return '\n'.join(lines + ['- ' + item for item in summary['limitations']]) + '\n'


def run(out, train_episodes=120, validation_episodes=80, test_episodes=120, seed=7, draws=2000):
    """Run the comparison into ``out`` and return ``(summary, exit_code)``."""
    from .model_selection import prepare
    from .pandas_analysis import MAX_EPISODES, MIN_EPISODES
    sizes = {'train': train_episodes, 'validation': validation_episodes, 'test': test_episodes}
    for name, size in sizes.items():
        if isinstance(size, bool) or not isinstance(size, int) or not MIN_EPISODES <= size <= MAX_EPISODES:
            raise ValueError(f'{name} episodes must be an integer in [{MIN_EPISODES}, {MAX_EPISODES}]')
    _check_draws(draws)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    table, raw, problems = prepare(out, sizes)
    supervised = fit_selected(table, seed)
    forest = isolation_scores(raw, table, seed)
    y_test = table[table['split'] == 'test']['label'].to_numpy()
    name_a, name_b = f"supervised {supervised['model']}", 'isolation_forest'
    comparison = compare(y_test, predictions(supervised['test_scores'], supervised['threshold']),
                         predictions(forest['test_scores'], forest['threshold']), name_a, name_b, draws, seed)
    summary = {'experiment': 'uncertainty-telemetry-v1', 'data_kind': 'synthetic', 'provenance': provenance(),
               'episodes': sizes, 'draws': draws, 'seed': seed, 'comparison': comparison,
               'integrity_problems': problems, 'limitations': LIMITATIONS}
    write_json(out / 'summary.json', summary)
    (out / 'REPORT.md').write_text(render(summary), encoding='utf-8')
    return summary, 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m portfolio.uncertainty', description=__doc__.split('\n')[0])
    parser.add_argument('--out', required=True, help='output directory (model_selection_warehouse.db is rebuilt there)')
    parser.add_argument('--train-episodes', type=int, default=120)
    parser.add_argument('--validation-episodes', type=int, default=80)
    parser.add_argument('--test-episodes', type=int, default=120)
    parser.add_argument('--draws', type=int, default=2000)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args(argv)
    try:
        summary, code = run(args.out, args.train_episodes, args.validation_episodes, args.test_episodes, args.seed,
                            args.draws)
    except ValueError as error:
        parser.error(str(error))
    comparison = summary['comparison']
    print(json.dumps({'f1_difference': comparison['paired_f1_difference']['f1_difference'],
                      'f1_difference_ci95': comparison['paired_f1_difference']['ci95'],
                      'mcnemar_p_value': comparison['mcnemar']['p_value'],
                      'verdict': comparison['verdict']['status'],
                      'integrity_problems': summary['integrity_problems']}), flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
