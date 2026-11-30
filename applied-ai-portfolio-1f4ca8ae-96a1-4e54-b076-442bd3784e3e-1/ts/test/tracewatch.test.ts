import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import { ValidationError } from '../src/stats';
import {
  DriftFeature,
  makeWatchConfig,
  parseWatchJsonl,
  validateWatchRecord,
  watch,
  WatchConfig,
  WatchRecord,
  WatchReport,
} from '../src/tracewatch';

/** Hand-built records: constant latency 100, all healthy, constant output_tokens 50, no score. */
function stream(
  prefix: string,
  n: number,
  startMs: number,
  intervalMs: number,
  make: (i: number) => Partial<WatchRecord> = () => ({}),
): WatchRecord[] {
  const rows: WatchRecord[] = [];
  for (let i = 0; i < n; i += 1) {
    rows.push({
      request_id: `${prefix}-${i}`,
      ts_ms: startMs + i * intervalMs,
      latency_ms: 100,
      ok: true,
      ungrounded: false,
      invalid_citation: false,
      format_violation: false,
      output_tokens: 50,
      score: null,
      ...make(i),
    });
  }
  return rows;
}

const BASE = (): WatchRecord[] => stream('b', 100, 0, 10);
const CURRENT_START = 10000;

function close(actual: number, expected: number, tolerance = 1e-9): void {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
}

function defined<T>(value: T | null | undefined): T {
  if (value === null || value === undefined) {
    throw new Error('expected a value');
  }
  return value;
}

function summary(report: WatchReport): string[][] {
  return report.findings.map((f) => [f.rule, f.metric, f.severity]);
}

function throwsValidation(fn: () => unknown, pattern: RegExp): void {
  assert.throws(fn, (error: unknown) => error instanceof ValidationError && pattern.test(error.message), String(pattern));
}

test('window latency percentiles match hand-computed values', () => {
  const cfg = makeWatchConfig({ min_window: 5, min_baseline: 5 });
  const current = stream('c', 5, CURRENT_START, 10, (i) => ({ latency_ms: (i + 1) * 10 }));
  const report = watch(stream('b', 5, 0, 10), current, cfg);
  const latency = defined(report.windows[0].latency);
  assert.equal(latency.count, 5);
  assert.equal(latency.p50_ms, 30);
  close(latency.p95_ms, 48); // 40 + 0.8 * (50 - 40)
  close(latency.p99_ms, 49.6); // 40 + 0.96 * (50 - 40)
  assert.equal(report.verdict, 'ok');
  assert.equal(report.baseline.latency.p95_ms, 100);
});

test('latency rule: strict boundary, warn above 1.25x and alert above 1.5x of the baseline p95', () => {
  const run = (latency: number): WatchReport =>
    watch(BASE(), stream('c', 40, CURRENT_START, 10, () => ({ latency_ms: latency })));
  assert.equal(run(125).verdict, 'ok'); // exactly at the warn limit is not above it
  const warn = run(130);
  assert.equal(warn.verdict, 'warn');
  assert.deepEqual(summary(warn), [['latency_p95_ratio', 'p95_ms', 'warn']]);
  assert.deepEqual(warn.failure_modes, ['latency_regression']);
  assert.equal(warn.findings[0].threshold, 125);
  const alert = run(160);
  assert.equal(alert.verdict, 'alert');
  assert.deepEqual(summary(alert), [['latency_p95_ratio', 'p95_ms', 'alert']]);
  assert.equal(alert.findings[0].threshold, 150);
});

test('error-rate rule: warn on a raised point estimate, alert once the Wilson lower bound clears the margin', () => {
  const run = (errors: number): WatchReport =>
    watch(BASE(), stream('c', 40, CURRENT_START, 10, (i) => ({ ok: i >= errors })));
  assert.equal(run(0).verdict, 'ok');
  const warn = run(3); // 3/40 = 0.075 > 0.05, Wilson lower bound about 0.026
  assert.deepEqual(summary(warn), [['rate_margin', 'error_rate', 'warn']]);
  assert.deepEqual(warn.failure_modes, ['error_surge']);
  const alert = run(10); // 10/40 = 0.25, Wilson lower bound about 0.14
  assert.deepEqual(summary(alert), [['rate_margin', 'error_rate', 'alert']]);
  assert.equal(alert.verdict, 'alert');
});

test('hallucination-proxy rule counts a record once when both flags are set', () => {
  const run = (make: (i: number) => Partial<WatchRecord>): WatchReport => watch(BASE(), stream('c', 40, CURRENT_START, 10, make));
  const both = run((i) => ({ ungrounded: i < 2, invalid_citation: i < 2 }));
  assert.equal(both.windows[0].rates?.hallucination_proxy_rate.count, 2);
  assert.equal(both.verdict, 'ok'); // 2/40 = 0.05 is not above 0 + 0.05 (double counting would give warn)
  const warn = run((i) => ({ invalid_citation: i < 3 }));
  assert.deepEqual(summary(warn), [['rate_margin', 'hallucination_proxy_rate', 'warn']]);
  const alert = run((i) => ({ ungrounded: i < 10 }));
  assert.deepEqual(summary(alert), [['rate_margin', 'hallucination_proxy_rate', 'alert']]);
  assert.deepEqual(alert.failure_modes, ['hallucination_proxy_surge']);
});

test('format-violation rule fires on its own', () => {
  const report = watch(BASE(), stream('c', 40, CURRENT_START, 10, (i) => ({ format_violation: i < 10 })));
  assert.deepEqual(summary(report), [['rate_margin', 'format_violation_rate', 'alert']]);
  assert.deepEqual(report.failure_modes, ['format_violation_surge']);
});

test('Wilson bounds after zero flags: lower bound 0 and upper bound z^2 / (n + z^2)', () => {
  const report = watch(BASE(), stream('c', 40, CURRENT_START, 10));
  const stat = defined(report.windows[0].rates?.hallucination_proxy_rate);
  assert.equal(stat.count, 0);
  close(stat.wilson_low, 0);
  close(stat.wilson_high, 0.08762, 1e-4);
  assert.equal(report.verdict, 'ok');
});

function driftBaseline(): WatchRecord[] {
  return stream('b', 100, 0, 10, (i) => ({ output_tokens: i + 1 }));
}

test('PSI rule fires alone when the KS rule is disabled through the configuration', () => {
  const cfg = makeWatchConfig({ ks_alpha_warn: 1e-299, ks_alpha_alert: 1e-300 });
  const report = watch(driftBaseline(), stream('c', 40, CURRENT_START, 10, () => ({ output_tokens: 100 })), cfg);
  assert.deepEqual(summary(report), [['psi', 'output_tokens', 'alert']]);
  assert.deepEqual(report.failure_modes, ['output_tokens_drift']);
  assert.ok((report.windows[0].drift.output_tokens?.psi ?? 0) > 0.25);
});

test('KS rule fires alone when the PSI rule is disabled; distance 0.99 against critical value near 0.416', () => {
  const cfg = makeWatchConfig({ psi_warn: 1e8, psi_alert: 1e9 });
  const report = watch(driftBaseline(), stream('c', 40, CURRENT_START, 10, () => ({ output_tokens: 100 })), cfg);
  assert.deepEqual(summary(report), [['ks', 'output_tokens', 'alert']]);
  const drift = defined(report.windows[0].drift.output_tokens);
  close(drift.ks, 0.99);
  close(drift.ks_critical_alert, 0.4162, 1e-3);
  assert.equal(drift.n_baseline, 100);
  assert.equal(drift.n_window, 40);
});

test('identical baseline and current distributions give PSI 0, KS 0 and an ok verdict', () => {
  const current = stream('c', 100, CURRENT_START, 10, (i) => ({ output_tokens: i + 1 }));
  const report = watch(driftBaseline(), current);
  const drift = defined(report.windows[0].drift.output_tokens);
  assert.equal(drift.psi, 0);
  assert.equal(drift.ks, 0);
  assert.equal(report.verdict, 'ok');
  assert.deepEqual(report.findings, []);
});

test('two-sample KS distance on a small known pair is 0.5', () => {
  const cfg = makeWatchConfig({ min_window: 4, min_baseline: 4 });
  const baseline = stream('b', 4, 0, 10, (i) => ({ output_tokens: i + 1 })); // 1 2 3 4
  const current = stream('c', 4, CURRENT_START, 10, (i) => ({ output_tokens: i + 3 })); // 3 4 5 6
  const drift = defined(watch(baseline, current, cfg).windows[0].drift.output_tokens);
  assert.equal(drift.ks, 0.5);
});

test('score drift is computed only when the feature is present in enough records', () => {
  const noScore = watch(BASE(), stream('c', 40, CURRENT_START, 10));
  assert.equal(noScore.windows[0].drift.score, undefined);
  const baseline = stream('b', 100, 0, 10, (i) => ({ score: 0.5 + (i % 10) / 100 }));
  const current = stream('c', 40, CURRENT_START, 10, () => ({ score: 0.1 }));
  const report = watch(baseline, current);
  assert.ok(report.failure_modes.includes('score_drift'));
  assert.equal(report.verdict, 'alert');
});

test('small windows and small baselines give insufficient_data and no findings', () => {
  const tinyWindow = watch(BASE(), stream('c', 10, CURRENT_START, 10, () => ({ ok: false })));
  assert.equal(tinyWindow.verdict, 'insufficient_data');
  assert.equal(tinyWindow.windows[0].verdict, 'insufficient_data');
  assert.deepEqual(tinyWindow.findings, []);
  assert.match(tinyWindow.reason ?? '', /min_window 30/);
  const smallBaseline = watch(stream('b', 50, 0, 10), stream('c', 40, CURRENT_START, 10, () => ({ ok: false })));
  assert.equal(smallBaseline.verdict, 'insufficient_data');
  assert.deepEqual(smallBaseline.findings, []);
  assert.match(smallBaseline.reason ?? '', /min_baseline 100/);
});

test('windows give early warning: first warn window precedes the first alert window', () => {
  // 25 ms spacing and 1000 ms windows: records 0-39 fall in window 0, 40-79 in window 1, 80-89 in window 2.
  const current = stream('c', 90, 100000, 25, (i) => {
    if (i < 3) {
      return { ok: false }; // window 0: 3 of 40 -> warn
    }
    if (i >= 40 && i < 50) {
      return { ok: false }; // window 1: 10 of 40 -> alert
    }
    return i >= 80 ? { ok: false } : {}; // window 2: 10 records, below min_window
  });
  const report = watch(BASE(), current, makeWatchConfig({ window_ms: 1000 }));
  assert.deepEqual(
    report.windows.map((w) => [w.index, w.count, w.verdict]),
    [
      [0, 40, 'warn'],
      [1, 40, 'alert'],
      [2, 10, 'insufficient_data'],
    ],
  );
  assert.equal(report.first_warn_window, 0);
  assert.equal(report.first_alert_window, 1);
  assert.equal(report.verdict, 'alert');
  assert.deepEqual(report.failure_modes, ['error_surge']);
  assert.ok(report.findings.every((f) => f.window_index === 0 || f.window_index === 1));
});

test('a healthy first window keeps first_warn_window at the first affected window', () => {
  const current = stream('c', 80, 100000, 25, (i) => (i >= 40 && i < 50 ? { ok: false } : {}));
  const report = watch(BASE(), current, makeWatchConfig({ window_ms: 1000 }));
  assert.deepEqual(report.windows.map((w) => w.verdict), ['ok', 'alert']);
  assert.equal(report.first_warn_window, 1);
  assert.equal(report.first_alert_window, 1);
  const healthy = watch(BASE(), stream('c', 80, 100000, 25), makeWatchConfig({ window_ms: 1000 }));
  assert.equal(healthy.verdict, 'ok');
  assert.equal(healthy.first_warn_window, null);
  assert.equal(healthy.first_alert_window, null);
});

test('the same input gives the same report, in any input order, and inputs are not mutated', () => {
  const freeze = (rows: WatchRecord[]): readonly WatchRecord[] => {
    rows.forEach((r) => Object.freeze(r));
    return Object.freeze(rows);
  };
  const baseline = freeze(BASE());
  const ordered = stream('c', 60, CURRENT_START, 10, (i) => ({ latency_ms: 100 + (i % 7) * 10, ok: i % 9 !== 0 }));
  const reversed = freeze([...ordered].reverse());
  const idsBefore = reversed.map((r) => r.request_id);
  const cfg = makeWatchConfig({ window_ms: 300 });
  const a = watch(baseline, reversed, cfg);
  const b = watch(baseline, reversed, cfg);
  const c = watch(baseline, ordered, cfg);
  assert.equal(JSON.stringify(a), JSON.stringify(b));
  assert.equal(JSON.stringify(a), JSON.stringify(c));
  assert.deepEqual(reversed.map((r) => r.request_id), idsBefore);
  assert.match(a.scope, /not live monitoring/);
});

test('empty inputs, duplicate ids and a zero baseline p95 are rejected', () => {
  throwsValidation(() => watch([], stream('c', 40, CURRENT_START, 10)), /baseline is empty/);
  throwsValidation(() => watch(BASE(), []), /no current records/);
  const dup = stream('c', 40, CURRENT_START, 10);
  dup[5] = { ...dup[5], request_id: dup[2].request_id };
  throwsValidation(() => watch(BASE(), dup), /current: record 5: duplicate request_id 'c-2' \(first seen at record 2\)/);
  throwsValidation(
    () => watch(stream('b', 100, 0, 10, () => ({ latency_ms: 0 })), stream('c', 40, CURRENT_START, 10)),
    /baseline p95 latency must be positive/,
  );
  throwsValidation(() => watch([{ request_id: 'x' }], stream('c', 40, CURRENT_START, 10)), /baseline: record 0:/);
});

test('invalid configurations are rejected', () => {
  const bad: Partial<WatchConfig>[] = [
    { min_window: 0 },
    { min_baseline: 1.5 },
    { window_ms: 0 },
    { window_ms: -5 },
    { window_ms: Number.NaN },
    { latency_warn_ratio: 1 },
    { latency_warn_ratio: 2, latency_alert_ratio: 1.5 },
    { rate_margin: 1 },
    { psi_warn: 0 },
    { psi_warn: 0.3 },
    { ks_alpha_alert: 0.5 },
    { ks_alpha_warn: 1 },
    { psi_bins: 1 },
    { drift_features: ['bogus' as unknown as DriftFeature] },
  ];
  for (const overrides of bad) {
    assert.throws(() => makeWatchConfig(overrides), ValidationError, JSON.stringify(overrides));
  }
  assert.doesNotThrow(() => makeWatchConfig());
});

const GOOD = { request_id: 'r1', ts_ms: 0, latency_ms: 12.5, ok: true, ungrounded: false };

test('a minimal record validates and optional fields take their defaults', () => {
  assert.deepEqual(validateWatchRecord(GOOD), {
    request_id: 'r1',
    ts_ms: 0,
    latency_ms: 12.5,
    ok: true,
    ungrounded: false,
    invalid_citation: false,
    format_violation: false,
    output_tokens: null,
    score: null,
  });
});

test('record validation rejects non-objects, unknown keys, wrong types and non-finite numbers', () => {
  const bad: unknown[] = [
    'text',
    [],
    null,
    { ...GOOD, extra: 1 },
    { ...GOOD, request_id: '' },
    { ...GOOD, request_id: 5 },
    { ...GOOD, ts_ms: -1 },
    { ...GOOD, latency_ms: '1' },
    { ...GOOD, latency_ms: Number.POSITIVE_INFINITY },
    { ...GOOD, ok: 'yes' },
    { request_id: 'r1', ts_ms: 0, latency_ms: 1, ok: true },
    { ...GOOD, invalid_citation: 'no' },
    { ...GOOD, format_violation: 1 },
    { ...GOOD, output_tokens: -1 },
    { ...GOOD, output_tokens: Number.NaN },
    { ...GOOD, score: 'x' },
  ];
  for (const value of bad) {
    assert.throws(() => validateWatchRecord(value), ValidationError, JSON.stringify(value));
  }
});

test('JSONL parsing reports the first bad line, duplicate ids and empty input', () => {
  const line = (id: string, extra: Record<string, unknown> = {}): string => JSON.stringify({ ...GOOD, request_id: id, ...extra });
  const ok = parseWatchJsonl(`\n${line('a')}\n\n${line('b')}\n`, 'trace');
  assert.deepEqual(ok.map((r) => r.request_id), ['a', 'b']);
  throwsValidation(() => parseWatchJsonl(`${line('a')}\n${line('b')}\n{not json\n`, 'trace'), /trace: line 3: invalid JSON/);
  throwsValidation(() => parseWatchJsonl(`${line('a')}\n${line('b', { extra: 1 })}\n{not json\n`, 'trace'), /trace: line 2: unknown key 'extra'/);
  throwsValidation(
    () => parseWatchJsonl(`${line('a')}\n${line('b')}\n${line('a')}\n`, 'trace'),
    /trace: line 3: duplicate request_id 'a' \(first seen on line 1\)/,
  );
  throwsValidation(
    () => parseWatchJsonl('{"request_id":"a","ts_ms":0,"latency_ms":1e999,"ok":true,"ungrounded":false}\n', 'trace'),
    /trace: line 1: 'latency_ms' must be a finite/,
  );
  throwsValidation(() => parseWatchJsonl('\n  \n', 'trace'), /trace: no records found/);
});

test('records survive a JSONL round trip unchanged', () => {
  const rows = stream('c', 20, CURRENT_START, 10, (i) => ({ latency_ms: 90 + i / 3, score: i % 2 === 0 ? 0.25 : null }));
  const text = rows.map((r) => JSON.stringify(r)).join('\n');
  assert.deepEqual(parseWatchJsonl(text, 'trace'), rows);
});
