/**
 * Windowed monitor over request records: latency percentiles, hallucination-proxy rates and PSI/KS drift
 * against a reference period. Logic and thresholds mirror `monitor` in `portfolio/llm_quality_ops.py`.
 *
 * Scope: offline replay on synthetic or recorded traces. Alert thresholds are uncalibrated defaults.
 */
import { ksCritical, ksStatistic, latencyStats, LatencyStats, psi, ValidationError, wilson } from './stats';
import { FlagKey, RequestRecord, validateRecord } from './traces';

export const SCOPE =
  'Offline replay on synthetic or recorded request streams; not live monitoring and not a production ' +
  'deployment. Hallucination figures are proxies (cited ids absent from the supplied passages, answers not ' +
  'found in the cited text, abstention rate), not a general hallucination measurement. Thresholds are ' +
  'uncalibrated defaults.';

export type DriftFeature = 'input_tokens' | 'output_tokens' | 'retrieval_score';

export interface MonitorConfig {
  window_ms: number;
  min_window_count: number;
  min_reference: number;
  latency_ratio: number;
  rate_margin: number;
  psi_bins: number;
  psi_alert: number;
  ks_alpha: number;
  drift_features: DriftFeature[];
}

export const DEFAULT_CONFIG: MonitorConfig = {
  window_ms: 20000,
  min_window_count: 30,
  min_reference: 100,
  latency_ratio: 1.5,
  rate_margin: 0.05,
  psi_bins: 5,
  psi_alert: 0.25,
  ks_alpha: 0.0001,
  drift_features: ['input_tokens', 'output_tokens', 'retrieval_score'],
};

const KNOWN_FEATURES: readonly string[] = ['input_tokens', 'output_tokens', 'retrieval_score'];

export function validateConfig(config: MonitorConfig): MonitorConfig {
  if (!(config.window_ms > 0)) {
    throw new ValidationError('window_ms must be positive');
  }
  if (!(config.min_window_count >= 1) || !(config.min_reference >= 1)) {
    throw new ValidationError('minimum counts must be >= 1');
  }
  if (!(config.latency_ratio > 1)) {
    throw new ValidationError('latency_ratio must exceed 1');
  }
  if (!(config.rate_margin >= 0 && config.rate_margin < 1)) {
    throw new ValidationError('rate_margin must be within [0, 1)');
  }
  if (
    !Number.isInteger(config.psi_bins) ||
    config.psi_bins < 2 ||
    !(config.psi_alert > 0) ||
    !(config.ks_alpha > 0 && config.ks_alpha < 1)
  ) {
    throw new ValidationError('invalid drift thresholds');
  }
  if (config.drift_features.some((f) => !KNOWN_FEATURES.includes(f))) {
    throw new ValidationError('unknown drift feature');
  }
  return config;
}

export function makeConfig(overrides: Partial<MonitorConfig> = {}): MonitorConfig {
  return validateConfig({ ...DEFAULT_CONFIG, ...overrides });
}

export interface Alert {
  window_index: number;
  window_start_ms: number;
  kind: string;
  metric: string;
  observed: number;
  reference: number;
  threshold: number;
  direction: 'up' | 'down';
}

export interface DriftStats {
  psi: number;
  ks: number;
  ks_critical: number;
}

export interface WindowReport {
  index: number;
  start_ms: number;
  count: number;
  status: 'evaluated' | 'insufficient_data';
  latency: LatencyStats | null;
  rates: Record<string, number> | null;
  drift: Record<string, DriftStats>;
}

export interface MonitorReport {
  status: 'ok' | 'alert';
  reference: { count: number; latency: LatencyStats; rates: Record<string, number> };
  windows: WindowReport[];
  alerts: Alert[];
  alert_kinds: string[];
  config: MonitorConfig;
  scope: string;
}

interface RateSpec {
  name: string;
  flag: FlagKey;
  kind: string;
  both: boolean;
}

// metric name, record flag, alert kind, alert on a decrease too
const RATES: readonly RateSpec[] = [
  { name: 'invalid_citation_rate', flag: 'invalid_citation', kind: 'hallucination_proxy', both: false },
  { name: 'ungrounded_rate', flag: 'ungrounded', kind: 'hallucination_proxy', both: false },
  { name: 'invalid_format_rate', flag: 'invalid_format', kind: 'format', both: false },
  { name: 'abstention_rate', flag: 'abstained', kind: 'abstention', both: true },
];

function rate(records: readonly RequestRecord[], flag: FlagKey): number {
  return records.filter((r) => r[flag]).length / records.length;
}

function featureValues(records: readonly RequestRecord[], feature: DriftFeature): number[] {
  const values: number[] = [];
  for (const r of records) {
    const v = r[feature];
    if (v !== null) {
      values.push(v);
    }
  }
  return values;
}

/**
 * Compare windows of `current` records with `reference` and return statistics and alerts.
 *
 * Latency: a window p95/p99 above `latency_ratio` times the reference value alerts. Rates: a window alerts
 * when its Wilson 95% interval lies entirely beyond the reference rate by `rate_margin` (above only, except
 * abstention which also alerts below). Drift: PSI >= `psi_alert` or a KS distance above its asymptotic
 * critical value at `ks_alpha`. Windows with fewer than `min_window_count` records are reported as
 * `insufficient_data` and never alert.
 */
export function monitor(
  reference: readonly unknown[],
  current: readonly unknown[],
  config: MonitorConfig = DEFAULT_CONFIG,
): MonitorReport {
  const cfg = validateConfig(config);
  const ref = reference.map((r) => validateRecord(r));
  const cur = current.map((r) => validateRecord(r)).sort((a, b) => a.ts_ms - b.ts_ms);
  if (ref.length < cfg.min_reference) {
    throw new ValidationError(`need at least ${cfg.min_reference} reference records, got ${ref.length}`);
  }
  if (cur.length === 0) {
    throw new ValidationError('no current records to monitor');
  }
  const refLatency = latencyStats(ref.map((r) => r.latency_ms));
  const refRates: Record<string, number> = {};
  for (const spec of RATES) {
    refRates[spec.name] = rate(ref, spec.flag);
  }
  const refFeatures = new Map<DriftFeature, number[]>();
  for (const feature of cfg.drift_features) {
    refFeatures.set(feature, featureValues(ref, feature));
  }
  const t0 = cur[0].ts_ms;
  const buckets = new Map<number, RequestRecord[]>();
  for (const r of cur) {
    const index = Math.floor((r.ts_ms - t0) / cfg.window_ms);
    const bucket = buckets.get(index);
    if (bucket) {
      bucket.push(r);
    } else {
      buckets.set(index, [r]);
    }
  }
  const windows: WindowReport[] = [];
  const alerts: Alert[] = [];
  for (const index of [...buckets.keys()].sort((a, b) => a - b)) {
    const recs = buckets.get(index) as RequestRecord[];
    const start = t0 + index * cfg.window_ms;
    const window: WindowReport = {
      index,
      start_ms: start,
      count: recs.length,
      status: 'insufficient_data',
      latency: null,
      rates: null,
      drift: {},
    };
    windows.push(window);
    if (recs.length < cfg.min_window_count) {
      continue;
    }
    window.status = 'evaluated';
    const alert = (
      kind: string,
      metric: string,
      observed: number,
      referenceValue: number,
      threshold: number,
      direction: 'up' | 'down' = 'up',
    ): void => {
      alerts.push({
        window_index: index,
        window_start_ms: start,
        kind,
        metric,
        observed,
        reference: referenceValue,
        threshold,
        direction,
      });
    };

    const stats = latencyStats(recs.map((r) => r.latency_ms));
    window.latency = stats;
    for (const metric of ['p95_ms', 'p99_ms'] as const) {
      const threshold = refLatency[metric] * cfg.latency_ratio;
      if (stats[metric] > threshold) {
        alert('latency', metric, stats[metric], refLatency[metric], threshold);
      }
    }
    const windowRates: Record<string, number> = {};
    window.rates = windowRates;
    for (const spec of RATES) {
      const hits = recs.filter((r) => r[spec.flag]).length;
      const observed = hits / recs.length;
      windowRates[spec.name] = observed;
      const [low, high] = wilson(hits, recs.length);
      const base = refRates[spec.name];
      if (low > base + cfg.rate_margin) {
        alert(spec.kind, spec.name, observed, base, base + cfg.rate_margin);
      } else if (spec.both && high < base - cfg.rate_margin) {
        alert(spec.kind, spec.name, observed, base, base - cfg.rate_margin, 'down');
      }
    }
    for (const feature of cfg.drift_features) {
      const refValues = refFeatures.get(feature) as number[];
      const values = featureValues(recs, feature);
      if (refValues.length < cfg.min_reference || values.length < cfg.min_window_count) {
        continue;
      }
      const valuePsi = psi(refValues, values, cfg.psi_bins);
      const distance = ksStatistic(refValues, values);
      const critical = ksCritical(refValues.length, values.length, cfg.ks_alpha);
      window.drift[feature] = { psi: valuePsi, ks: distance, ks_critical: critical };
      if (valuePsi >= cfg.psi_alert) {
        alert('drift', `psi:${feature}`, valuePsi, 0, cfg.psi_alert);
      }
      if (distance > critical) {
        alert('drift', `ks:${feature}`, distance, 0, critical);
      }
    }
  }
  return {
    status: alerts.length > 0 ? 'alert' : 'ok',
    reference: { count: ref.length, latency: refLatency, rates: refRates },
    windows,
    alerts,
    alert_kinds: [...new Set(alerts.map((a) => a.kind))].sort(),
    config: cfg,
    scope: SCOPE,
  };
}
