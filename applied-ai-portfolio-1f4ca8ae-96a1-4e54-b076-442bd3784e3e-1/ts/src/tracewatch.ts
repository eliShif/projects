/**
 * Trace-window watch: graded health verdicts for a window of recorded request traces compared with a baseline.
 *
 * Inputs are flat JSONL request records (one per line). For each window the module reports latency
 * p50/p95/p99, error and hallucination-proxy rates with Wilson intervals, PSI/KS drift of numeric features,
 * and findings with two severities (warn, alert), so that a mild shift is reported before a clear one.
 *
 * It reuses `stats.ts` (percentile, Wilson, PSI, KS), `jsonl.ts` (line-numbered parsing) and the
 * `isPlainObject` helper of `traces.ts`. The earlier `monitor.ts` stays unchanged: it uses a span-based record
 * and a single alert level; this module adds a flat record with request ids, graded verdicts and
 * first-warning / first-alert window reporting.
 *
 * Scope: offline replay on recorded or synthetic traces. Not live monitoring. The hallucination figure is a
 * proxy computed from recorded flags (ungrounded answer or invalid citation), not a measured hallucination
 * rate. All thresholds are uncalibrated defaults.
 */
import { parseJsonlLenient, readTextFile } from './jsonl';
import { isNum, ksCritical, ksStatistic, latencyStats, LatencyStats, psi, ValidationError, wilson } from './stats';
import { isPlainObject } from './traces';

export const WATCH_SCOPE =
  'Offline replay over recorded or synthetic request traces; not live monitoring and not a production ' +
  'deployment. The hallucination figure is a proxy from recorded flags (ungrounded answer or invalid citation), ' +
  'not a measured hallucination rate. Thresholds are uncalibrated defaults.';

export interface WatchRecord {
  request_id: string;
  ts_ms: number;
  latency_ms: number;
  ok: boolean;
  ungrounded: boolean;
  invalid_citation: boolean;
  format_violation: boolean;
  output_tokens: number | null;
  score: number | null;
}

const ALLOWED_KEYS: readonly string[] = [
  'request_id',
  'ts_ms',
  'latency_ms',
  'ok',
  'ungrounded',
  'invalid_citation',
  'format_violation',
  'output_tokens',
  'score',
];

/** Check one record; unknown keys, wrong types and non-finite numbers are rejected. Optional fields default. */
export function validateWatchRecord(value: unknown): WatchRecord {
  if (!isPlainObject(value)) {
    throw new ValidationError('record must be an object');
  }
  for (const key of Object.keys(value)) {
    if (!ALLOWED_KEYS.includes(key)) {
      throw new ValidationError(`unknown key '${key}'`);
    }
  }
  const id = value.request_id;
  if (typeof id !== 'string' || id.length === 0) {
    throw new ValidationError("'request_id' must be a non-empty string");
  }
  for (const key of ['ts_ms', 'latency_ms'] as const) {
    const v = value[key];
    if (!isNum(v) || v < 0) {
      throw new ValidationError(`'${key}' must be a finite non-negative number`);
    }
  }
  for (const key of ['ok', 'ungrounded'] as const) {
    if (typeof value[key] !== 'boolean') {
      throw new ValidationError(`'${key}' must be a boolean`);
    }
  }
  for (const key of ['invalid_citation', 'format_violation'] as const) {
    const v = value[key];
    if (v !== undefined && typeof v !== 'boolean') {
      throw new ValidationError(`'${key}' must be a boolean when present`);
    }
  }
  const tokens = value.output_tokens;
  if (tokens !== undefined && tokens !== null && (!isNum(tokens) || tokens < 0)) {
    throw new ValidationError("'output_tokens' must be a finite non-negative number or null");
  }
  const score = value.score;
  if (score !== undefined && score !== null && !isNum(score)) {
    throw new ValidationError("'score' must be a finite number or null");
  }
  return {
    request_id: id,
    ts_ms: value.ts_ms as number,
    latency_ms: value.latency_ms as number,
    ok: value.ok as boolean,
    ungrounded: value.ungrounded as boolean,
    invalid_citation: value.invalid_citation === true,
    format_violation: value.format_violation === true,
    output_tokens: tokens === undefined ? null : (tokens as number | null),
    score: score === undefined ? null : (score as number | null),
  };
}

/** Validate an in-memory list of records; a repeated request_id is rejected with both positions. */
export function validateWatchRecords(rows: readonly unknown[], label: string): WatchRecord[] {
  const seen = new Map<string, number>();
  return rows.map((row, index) => {
    let record: WatchRecord;
    try {
      record = validateWatchRecord(row);
    } catch (error) {
      if (error instanceof ValidationError) {
        throw new ValidationError(`${label}: record ${index}: ${error.message}`);
      }
      throw error;
    }
    const prior = seen.get(record.request_id);
    if (prior !== undefined) {
      throw new ValidationError(
        `${label}: record ${index}: duplicate request_id '${record.request_id}' (first seen at record ${prior})`,
      );
    }
    seen.set(record.request_id, index);
    return record;
  });
}

/** Parse JSONL text; the error names the first bad line (invalid JSON, bad record or duplicate request_id). */
export function parseWatchJsonl(text: string, label: string): WatchRecord[] {
  const { rows, errors, nonBlank } = parseJsonlLenient(text);
  if (nonBlank === 0) {
    throw new ValidationError(`${label}: no records found`);
  }
  let problem: { line: number; message: string } | null =
    errors.length > 0 ? { line: errors[0].line, message: 'invalid JSON' } : null;
  const seen = new Map<string, number>();
  const records: WatchRecord[] = [];
  for (const row of rows) {
    if (problem !== null && row.line > problem.line) {
      break;
    }
    try {
      const record = validateWatchRecord(row.value);
      const prior = seen.get(record.request_id);
      if (prior !== undefined) {
        throw new ValidationError(`duplicate request_id '${record.request_id}' (first seen on line ${prior})`);
      }
      seen.set(record.request_id, row.line);
      records.push(record);
    } catch (error) {
      if (error instanceof ValidationError) {
        problem = { line: row.line, message: error.message };
        break;
      }
      throw error;
    }
  }
  if (problem !== null) {
    throw new ValidationError(`${label}: line ${problem.line}: ${problem.message}`);
  }
  return records;
}

export function loadWatchJsonl(file: string, label: string): WatchRecord[] {
  return parseWatchJsonl(readTextFile(file, label), label);
}

export type DriftFeature = 'output_tokens' | 'score';
export type Severity = 'warn' | 'alert';
export type Verdict = 'ok' | 'warn' | 'alert' | 'insufficient_data';

export interface WatchConfig {
  min_window: number;
  min_baseline: number;
  /** Window length in ms; null evaluates all current records as one window. */
  window_ms: number | null;
  latency_warn_ratio: number;
  latency_alert_ratio: number;
  rate_margin: number;
  psi_warn: number;
  psi_alert: number;
  ks_alpha_warn: number;
  ks_alpha_alert: number;
  psi_bins: number;
  drift_features: DriftFeature[];
}

/** Uncalibrated defaults chosen for the synthetic streams in this package. */
export const DEFAULT_WATCH_CONFIG: WatchConfig = {
  min_window: 30,
  min_baseline: 100,
  window_ms: null,
  latency_warn_ratio: 1.25,
  latency_alert_ratio: 1.5,
  rate_margin: 0.05,
  psi_warn: 0.1,
  psi_alert: 0.25,
  ks_alpha_warn: 0.01,
  ks_alpha_alert: 0.0001,
  psi_bins: 5,
  drift_features: ['output_tokens', 'score'],
};

const KNOWN_FEATURES: readonly string[] = ['output_tokens', 'score'];

export function validateWatchConfig(config: WatchConfig): WatchConfig {
  if (!Number.isInteger(config.min_window) || config.min_window < 1) {
    throw new ValidationError('min_window must be an integer >= 1');
  }
  if (!Number.isInteger(config.min_baseline) || config.min_baseline < 1) {
    throw new ValidationError('min_baseline must be an integer >= 1');
  }
  if (config.window_ms !== null && !(isNum(config.window_ms) && config.window_ms > 0)) {
    throw new ValidationError('window_ms must be null or a positive number');
  }
  if (!(config.latency_warn_ratio > 1) || !(config.latency_alert_ratio > config.latency_warn_ratio)) {
    throw new ValidationError('latency ratios must satisfy 1 < warn < alert');
  }
  if (!(config.rate_margin >= 0 && config.rate_margin < 1)) {
    throw new ValidationError('rate_margin must be within [0, 1)');
  }
  if (!(config.psi_warn > 0) || !(config.psi_alert > config.psi_warn)) {
    throw new ValidationError('PSI thresholds must satisfy 0 < warn < alert');
  }
  if (
    !(config.ks_alpha_alert > 0) ||
    !(config.ks_alpha_warn > config.ks_alpha_alert) ||
    !(config.ks_alpha_warn < 1)
  ) {
    throw new ValidationError('KS alphas must satisfy 0 < alert < warn < 1');
  }
  if (!Number.isInteger(config.psi_bins) || config.psi_bins < 2) {
    throw new ValidationError('psi_bins must be an integer >= 2');
  }
  if (config.drift_features.some((f) => !KNOWN_FEATURES.includes(f))) {
    throw new ValidationError('unknown drift feature');
  }
  return config;
}

export function makeWatchConfig(overrides: Partial<WatchConfig> = {}): WatchConfig {
  return validateWatchConfig({ ...DEFAULT_WATCH_CONFIG, ...overrides });
}

export interface Finding {
  window_index: number;
  window_start_ms: number;
  rule: 'latency_p95_ratio' | 'rate_margin' | 'psi' | 'ks';
  metric: string;
  failure_mode: string;
  severity: Severity;
  observed: number;
  baseline: number;
  threshold: number;
}

export interface RateStat {
  count: number;
  rate: number;
  wilson_low: number;
  wilson_high: number;
  baseline: number;
}

export interface DriftStat {
  n_baseline: number;
  n_window: number;
  psi: number;
  ks: number;
  ks_critical_warn: number;
  ks_critical_alert: number;
}

export interface WindowReport {
  index: number;
  start_ms: number;
  count: number;
  verdict: Verdict;
  latency: LatencyStats | null;
  rates: Record<string, RateStat> | null;
  drift: Record<string, DriftStat>;
  findings: Finding[];
}

export interface WatchReport {
  verdict: Verdict;
  reason: string | null;
  baseline: { count: number; latency: LatencyStats; rates: Record<string, number> };
  windows: WindowReport[];
  findings: Finding[];
  failure_modes: string[];
  first_warn_window: number | null;
  first_alert_window: number | null;
  config: WatchConfig;
  scope: string;
}

interface RateRule {
  name: string;
  failure_mode: string;
  pick: (record: WatchRecord) => boolean;
}

/** The hallucination proxy counts a record once if it carries either flag. */
const RATE_RULES: readonly RateRule[] = [
  { name: 'error_rate', failure_mode: 'error_surge', pick: (r) => !r.ok },
  { name: 'hallucination_proxy_rate', failure_mode: 'hallucination_proxy_surge', pick: (r) => r.ungrounded || r.invalid_citation },
  { name: 'format_violation_rate', failure_mode: 'format_violation_surge', pick: (r) => r.format_violation },
];

function featureValues(records: readonly WatchRecord[], feature: DriftFeature): number[] {
  const values: number[] = [];
  for (const r of records) {
    const v = r[feature];
    if (v !== null) {
      values.push(v);
    }
  }
  return values;
}

function countWhere(records: readonly WatchRecord[], pick: (record: WatchRecord) => boolean): number {
  let hits = 0;
  for (const r of records) {
    if (pick(r)) {
      hits += 1;
    }
  }
  return hits;
}

/**
 * Compare windows of `current` with `baseline`.
 *
 * Rules (all thresholds from the configuration; comparisons are strict):
 *  - latency: window p95 above baseline p95 times the warn / alert ratio.
 *  - rates (error, hallucination proxy, format violation): warn when the window rate exceeds the baseline rate
 *    plus the margin, alert when the lower Wilson 95% bound exceeds it.
 *  - drift (per numeric feature): PSI above the warn / alert limit; KS distance above the asymptotic critical
 *    value at the warn / alert alpha.
 * A window with fewer than `min_window` records, or any window when the baseline has fewer than
 * `min_baseline` records, is `insufficient_data` and produces no findings.
 * The overall verdict is the worst evaluated window; with no evaluated window it is `insufficient_data`.
 * Inputs are not modified and the same input always gives the same report.
 */
export function watch(
  baselineInput: readonly unknown[],
  currentInput: readonly unknown[],
  config: WatchConfig = DEFAULT_WATCH_CONFIG,
): WatchReport {
  const cfg = validateWatchConfig(config);
  const baseline = validateWatchRecords(baselineInput, 'baseline');
  const current = validateWatchRecords(currentInput, 'current').sort((a, b) => a.ts_ms - b.ts_ms);
  if (baseline.length === 0) {
    throw new ValidationError('baseline is empty');
  }
  if (current.length === 0) {
    throw new ValidationError('no current records to watch');
  }
  const baselineLatency = latencyStats(baseline.map((r) => r.latency_ms));
  const baselineRates: Record<string, number> = {};
  for (const rule of RATE_RULES) {
    baselineRates[rule.name] = countWhere(baseline, rule.pick) / baseline.length;
  }
  const baselineSufficient = baseline.length >= cfg.min_baseline;
  if (baselineSufficient && !(baselineLatency.p95_ms > 0)) {
    throw new ValidationError('baseline p95 latency must be positive to compare latency ratios');
  }
  const baselineFeatures = new Map<DriftFeature, number[]>();
  for (const feature of cfg.drift_features) {
    baselineFeatures.set(feature, featureValues(baseline, feature));
  }

  const t0 = current[0].ts_ms;
  const buckets = new Map<number, WatchRecord[]>();
  for (const r of current) {
    const index = cfg.window_ms === null ? 0 : Math.floor((r.ts_ms - t0) / cfg.window_ms);
    const bucket = buckets.get(index);
    if (bucket) {
      bucket.push(r);
    } else {
      buckets.set(index, [r]);
    }
  }

  const windows: WindowReport[] = [];
  for (const index of [...buckets.keys()].sort((a, b) => a - b)) {
    const recs = buckets.get(index) as WatchRecord[];
    const start = cfg.window_ms === null ? t0 : t0 + index * cfg.window_ms;
    const window: WindowReport = {
      index,
      start_ms: start,
      count: recs.length,
      verdict: 'insufficient_data',
      latency: null,
      rates: null,
      drift: {},
      findings: [],
    };
    windows.push(window);
    if (!baselineSufficient || recs.length < cfg.min_window) {
      continue;
    }
    const add = (
      rule: Finding['rule'],
      metric: string,
      failureMode: string,
      severity: Severity,
      observed: number,
      baselineValue: number,
      threshold: number,
    ): void => {
      window.findings.push({
        window_index: index,
        window_start_ms: start,
        rule,
        metric,
        failure_mode: failureMode,
        severity,
        observed,
        baseline: baselineValue,
        threshold,
      });
    };

    const latency = latencyStats(recs.map((r) => r.latency_ms));
    window.latency = latency;
    const warnLimit = baselineLatency.p95_ms * cfg.latency_warn_ratio;
    const alertLimit = baselineLatency.p95_ms * cfg.latency_alert_ratio;
    if (latency.p95_ms > alertLimit) {
      add('latency_p95_ratio', 'p95_ms', 'latency_regression', 'alert', latency.p95_ms, baselineLatency.p95_ms, alertLimit);
    } else if (latency.p95_ms > warnLimit) {
      add('latency_p95_ratio', 'p95_ms', 'latency_regression', 'warn', latency.p95_ms, baselineLatency.p95_ms, warnLimit);
    }

    const rates: Record<string, RateStat> = {};
    window.rates = rates;
    for (const rule of RATE_RULES) {
      const hits = countWhere(recs, rule.pick);
      const observed = hits / recs.length;
      const [low, high] = wilson(hits, recs.length);
      const base = baselineRates[rule.name];
      rates[rule.name] = { count: hits, rate: observed, wilson_low: low, wilson_high: high, baseline: base };
      const limit = base + cfg.rate_margin;
      if (low > limit) {
        add('rate_margin', rule.name, rule.failure_mode, 'alert', observed, base, limit);
      } else if (observed > limit) {
        add('rate_margin', rule.name, rule.failure_mode, 'warn', observed, base, limit);
      }
    }

    for (const feature of cfg.drift_features) {
      const baseValues = baselineFeatures.get(feature) as number[];
      const values = featureValues(recs, feature);
      if (baseValues.length < cfg.min_baseline || values.length < cfg.min_window) {
        continue;
      }
      const valuePsi = psi(baseValues, values, cfg.psi_bins);
      const distance = ksStatistic(baseValues, values);
      const criticalWarn = ksCritical(baseValues.length, values.length, cfg.ks_alpha_warn);
      const criticalAlert = ksCritical(baseValues.length, values.length, cfg.ks_alpha_alert);
      window.drift[feature] = {
        n_baseline: baseValues.length,
        n_window: values.length,
        psi: valuePsi,
        ks: distance,
        ks_critical_warn: criticalWarn,
        ks_critical_alert: criticalAlert,
      };
      const mode = `${feature}_drift`;
      if (valuePsi > cfg.psi_alert) {
        add('psi', feature, mode, 'alert', valuePsi, 0, cfg.psi_alert);
      } else if (valuePsi > cfg.psi_warn) {
        add('psi', feature, mode, 'warn', valuePsi, 0, cfg.psi_warn);
      }
      if (distance > criticalAlert) {
        add('ks', feature, mode, 'alert', distance, 0, criticalAlert);
      } else if (distance > criticalWarn) {
        add('ks', feature, mode, 'warn', distance, 0, criticalWarn);
      }
    }
    window.verdict = window.findings.some((f) => f.severity === 'alert')
      ? 'alert'
      : window.findings.length > 0
        ? 'warn'
        : 'ok';
  }

  const evaluated = windows.filter((w) => w.verdict !== 'insufficient_data');
  const findings = windows.flatMap((w) => w.findings);
  let verdict: Verdict = 'insufficient_data';
  let reason: string | null = null;
  if (!baselineSufficient) {
    reason = `baseline has ${baseline.length} records, fewer than min_baseline ${cfg.min_baseline}`;
  } else if (evaluated.length === 0) {
    reason = `no window has at least min_window ${cfg.min_window} records`;
  } else if (evaluated.some((w) => w.verdict === 'alert')) {
    verdict = 'alert';
  } else if (evaluated.some((w) => w.verdict === 'warn')) {
    verdict = 'warn';
  } else {
    verdict = 'ok';
  }
  const firstWarn = windows.find((w) => w.verdict === 'warn' || w.verdict === 'alert');
  const firstAlert = windows.find((w) => w.verdict === 'alert');
  return {
    verdict,
    reason,
    baseline: { count: baseline.length, latency: baselineLatency, rates: baselineRates },
    windows,
    findings,
    failure_modes: [...new Set(findings.map((f) => f.failure_mode))].sort(),
    first_warn_window: firstWarn ? firstWarn.index : null,
    first_alert_window: firstAlert ? firstAlert.index : null,
    config: cfg,
    scope: WATCH_SCOPE,
  };
}
