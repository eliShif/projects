import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import { DEFAULT_CONFIG, makeConfig, monitor } from '../src/monitor';
import { ValidationError } from '../src/stats';
import { CONTROL, SCENARIOS, scenarioReport, scenarioStream, syntheticRecords } from '../src/synthetic';
import { segmentedStream } from './helpers';

test('the same-distribution control raises no alert for several seeds', () => {
  for (const seed of [17, 31, 52]) {
    const report = scenarioReport(seed, CONTROL);
    assert.equal(report.status, 'ok', `seed ${seed}: ${JSON.stringify(report.alerts)}`);
    assert.equal(report.windows.length, 3);
    assert.ok(report.windows.every((w) => w.status === 'evaluated'));
  }
});

test('every injected fault is detected in every window', () => {
  for (const [name, scenario] of Object.entries(SCENARIOS)) {
    const report = scenarioReport(17, name);
    assert.equal(report.status, 'alert', name);
    const windows = new Set(
      report.alerts
        .filter((a) => a.kind === scenario.expect.kind && a.metric === scenario.expect.metric)
        .map((a) => a.window_index),
    );
    assert.deepEqual([...windows].sort(), ['0', '1', '2'].map(Number), name);
  }
});

test('a latency spike reports p95 and p99 and nothing else', () => {
  const report = scenarioReport(17, 'latency_spike');
  assert.deepEqual(report.alert_kinds, ['latency']);
  const metrics = new Set(report.alerts.map((a) => a.metric));
  assert.deepEqual([...metrics].sort(), ['p95_ms', 'p99_ms']);
});

test('a citation surge triggers neither latency nor drift alerts', () => {
  const report = scenarioReport(17, 'invalid_citation_surge');
  assert.deepEqual(report.alert_kinds, ['hallucination_proxy']);
  assert.ok(report.alerts.every((a) => a.metric === 'invalid_citation_rate' && a.direction === 'up'));
});

test('abstention alerts are two-sided', () => {
  const surge = scenarioReport(17, 'abstention_surge');
  const collapse = scenarioReport(17, 'abstention_collapse');
  assert.ok(surge.alerts.length > 0 && surge.alerts.every((a) => a.direction === 'up'));
  assert.ok(collapse.alerts.length > 0 && collapse.alerts.every((a) => a.direction === 'down'));
  for (const a of collapse.alerts) {
    assert.ok(a.observed < a.threshold && a.threshold < a.reference);
  }
});

test('input-length drift does not flag the unshifted features', () => {
  const report = scenarioReport(17, 'input_length_drift');
  const metrics = new Set(report.alerts.map((a) => a.metric));
  assert.ok(metrics.has('psi:input_tokens'));
  for (const metric of metrics) {
    assert.ok(metric.endsWith(':input_tokens'), `unexpected alert ${metric}`);
  }
  assert.deepEqual(report.alert_kinds, ['drift']);
});

test('alerts record observed value, reference value and threshold', () => {
  const report = scenarioReport(17, 'latency_spike');
  for (const alert of report.alerts) {
    assert.ok(Number.isFinite(alert.observed) && Number.isFinite(alert.reference) && Number.isFinite(alert.threshold));
    assert.ok(alert.observed > alert.threshold);
    assert.ok(Math.abs(alert.threshold - alert.reference * DEFAULT_CONFIG.latency_ratio) < 1e-9);
  }
});

test('a fault in one window is localised to that window', () => {
  const { reference, current } = segmentedStream(21, [{}, { latency_median_ms: 400 }, {}]);
  const report = monitor(reference, current, makeConfig());
  assert.equal(report.windows.length, 3);
  assert.equal(report.status, 'alert');
  assert.ok(report.alerts.every((a) => a.window_index === 1), JSON.stringify(report.alerts));
});

test('windows with too little data never alert', () => {
  const reference = syntheticRecords(9, 600);
  const faulty = { latency_median_ms: 5000, invalid_citation_rate: 1, input_tokens_mean: 4000 };
  const tiny = monitor(reference, syntheticRecords(10, 20, faulty, 60000), makeConfig());
  assert.equal(tiny.status, 'ok');
  assert.equal(tiny.windows[0].status, 'insufficient_data');
  assert.equal(tiny.windows[0].latency, null);

  const healthy = syntheticRecords(11, 200, {}, 60000);
  const trailing = syntheticRecords(12, 10, faulty, 80000);
  const mixed = monitor(reference, [...healthy, ...trailing], makeConfig());
  assert.equal(mixed.windows.length, 2);
  assert.equal(mixed.windows[1].status, 'insufficient_data');
  assert.equal(mixed.status, 'ok');
});

test('thresholds come from the configuration', () => {
  const latency = scenarioStream(17, 'latency_spike');
  const lenient = makeConfig({ latency_ratio: 100 });
  assert.equal(monitor(latency.reference, latency.current, lenient).status, 'ok');

  const citations = scenarioStream(17, 'invalid_citation_surge');
  assert.equal(monitor(citations.reference, citations.current, makeConfig({ rate_margin: 0.9 })).status, 'ok');

  const drift = scenarioStream(17, 'input_length_drift');
  const noDrift = makeConfig({ psi_alert: 1e6, ks_alpha: 1e-300 });
  assert.equal(monitor(drift.reference, drift.current, noDrift).status, 'ok');
  assert.equal(monitor(drift.reference, drift.current, makeConfig({ drift_features: ['retrieval_score'] })).status, 'ok');
});

test('drift is skipped for a feature that is absent from the records', () => {
  const { reference, current } = scenarioStream(17, CONTROL);
  const blank = (rows: typeof reference) => rows.map((r) => ({ ...r, retrieval_score: null }));
  const report = monitor(blank(reference), blank(current), makeConfig());
  assert.deepEqual(Object.keys(report.windows[0].drift).sort(), ['input_tokens', 'output_tokens']);
});

test('current records may arrive unsorted', () => {
  const { reference, current } = scenarioStream(17, 'format_failures');
  const forward = monitor(reference, current, makeConfig());
  const backward = monitor(reference, [...current].reverse(), makeConfig());
  assert.deepEqual(backward.alerts, forward.alerts);
});

test('invalid configuration is rejected', () => {
  const bad: Partial<typeof DEFAULT_CONFIG>[] = [
    { window_ms: 0 },
    { window_ms: Number.NaN },
    { min_window_count: 0 },
    { min_reference: 0 },
    { latency_ratio: 1 },
    { rate_margin: 1 },
    { rate_margin: -0.1 },
    { psi_bins: 1 },
    { psi_bins: 2.5 },
    { psi_alert: 0 },
    { ks_alpha: 0 },
    { ks_alpha: 1 },
  ];
  for (const overrides of bad) {
    assert.throws(() => makeConfig(overrides), ValidationError, JSON.stringify(overrides));
  }
  assert.throws(() => makeConfig({ drift_features: ['latency_ms' as never] }), ValidationError);
});

test('invalid inputs are rejected', () => {
  const { reference, current } = scenarioStream(17, CONTROL);
  assert.throws(() => monitor(reference.slice(0, 50), current, makeConfig()), /at least 100 reference records/);
  assert.throws(() => monitor(reference, [], makeConfig()), /no current records/);
  assert.throws(() => monitor(reference, [{ ...current[0], latency_ms: -5 }], makeConfig()), ValidationError);
  assert.throws(() => monitor(reference, [{ ...current[0], latency_ms: Number.NaN }], makeConfig()), ValidationError);
  assert.throws(() => monitor(reference, [{ ...current[0], ungrounded: 'no' }], makeConfig()), ValidationError);
  assert.throws(() => monitor([...reference.slice(0, 100), 'not a record'], current, makeConfig()), ValidationError);
});
