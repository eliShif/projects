/**
 * Seeded synthetic request traces for the trace-window watch, with injectable faults, demo file writer and a
 * finite self-check.
 *
 * The generator is a small deterministic PRNG, not a model of real traffic. Each fault scenario is a single
 * fixed-size shift. Detecting it shows that the rules work on that designed shift; it says nothing about
 * real-world detection rates or delay.
 */
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

import { writeJsonlNoOverwrite } from './jsonl';
import { makeRng } from './rng';
import { isNum, ValidationError } from './stats';
import {
  loadWatchJsonl,
  makeWatchConfig,
  parseWatchJsonl,
  validateWatchRecords,
  watch,
  WATCH_SCOPE,
  WatchRecord,
  WatchReport,
} from './tracewatch';

export interface WatchStreamParams {
  latency_median_ms: number;
  latency_sigma: number;
  error_rate: number;
  ungrounded_rate: number;
  invalid_citation_rate: number;
  format_violation_rate: number;
  output_tokens_mean: number;
  score_mean: number;
}

export const DEFAULT_WATCH_STREAM: WatchStreamParams = {
  latency_median_ms: 120,
  latency_sigma: 0.25,
  error_rate: 0.02,
  ungrounded_rate: 0.03,
  invalid_citation_rate: 0.02,
  format_violation_rate: 0.01,
  output_tokens_mean: 40,
  score_mean: 0.6,
};

/** Seeded request stream; faults are injected by overriding parameters. */
export function syntheticWatchRecords(
  seed: number,
  n: number,
  overrides: Partial<WatchStreamParams> = {},
  startMs = 0,
  intervalMs = 100,
  idPrefix = 'req',
): WatchRecord[] {
  if (!Number.isInteger(seed)) {
    throw new ValidationError('seed must be an integer');
  }
  if (!Number.isInteger(n) || n < 1) {
    throw new ValidationError('n must be a positive integer');
  }
  const p: WatchStreamParams = { ...DEFAULT_WATCH_STREAM, ...overrides };
  for (const key of ['error_rate', 'ungrounded_rate', 'invalid_citation_rate', 'format_violation_rate'] as const) {
    if (!isNum(p[key]) || p[key] < 0 || p[key] > 1) {
      throw new ValidationError(`${key} must be within [0, 1]`);
    }
  }
  for (const key of ['latency_median_ms', 'output_tokens_mean'] as const) {
    if (!isNum(p[key]) || p[key] <= 0) {
      throw new ValidationError(`${key} must be a positive number`);
    }
  }
  if (!isNum(p.latency_sigma) || p.latency_sigma < 0 || !isNum(p.score_mean)) {
    throw new ValidationError('latency_sigma must be >= 0 and score_mean a finite number');
  }
  if (!isNum(startMs) || startMs < 0 || !isNum(intervalMs) || intervalMs <= 0) {
    throw new ValidationError('startMs must be >= 0 and intervalMs > 0');
  }
  const rng = makeRng(seed, 'tracewatch');
  const normal = (): number => {
    const u1 = 1 - rng();
    const u2 = rng();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };
  const records: WatchRecord[] = [];
  for (let i = 0; i < n; i += 1) {
    records.push({
      request_id: `${idPrefix}-${i}`,
      ts_ms: startMs + i * intervalMs,
      latency_ms: p.latency_median_ms * Math.exp(p.latency_sigma * normal()),
      ok: rng() >= p.error_rate,
      ungrounded: rng() < p.ungrounded_rate,
      invalid_citation: rng() < p.invalid_citation_rate,
      format_violation: rng() < p.format_violation_rate,
      output_tokens: Math.max(1, Math.round(p.output_tokens_mean + 0.15 * p.output_tokens_mean * normal())),
      score: Math.min(1, Math.max(0, p.score_mean + 0.1 * normal())),
    });
  }
  return records;
}

export interface WatchScenario {
  overrides: Partial<WatchStreamParams>;
  expect_failure_mode: string;
}

export const WATCH_SCENARIOS: Record<string, WatchScenario> = {
  latency_regression: { overrides: { latency_median_ms: 300 }, expect_failure_mode: 'latency_regression' },
  hallucination_surge: { overrides: { ungrounded_rate: 0.25 }, expect_failure_mode: 'hallucination_proxy_surge' },
  error_surge: { overrides: { error_rate: 0.2 }, expect_failure_mode: 'error_surge' },
  format_surge: { overrides: { format_violation_rate: 0.2 }, expect_failure_mode: 'format_violation_surge' },
  output_drift: { overrides: { output_tokens_mean: 70 }, expect_failure_mode: 'output_tokens_drift' },
  score_drift: { overrides: { score_mean: 0.35 }, expect_failure_mode: 'score_drift' },
};

export const WATCH_CONTROL = 'control_same_distribution';
export const BASELINE_N = 600;
export const CURRENT_N = 600;
/** Window length used by the demo and the self-check: 200 records at 100 ms spacing. */
export const DEMO_WINDOW_MS = 20000;

export function watchScenarioStreams(
  seed: number,
  name: string,
  currentN = CURRENT_N,
): { baseline: WatchRecord[]; current: WatchRecord[] } {
  const scenario = WATCH_SCENARIOS[name];
  if (name !== WATCH_CONTROL && scenario === undefined) {
    throw new ValidationError(
      `unknown scenario '${name}'; known: ${[WATCH_CONTROL, ...Object.keys(WATCH_SCENARIOS)].join(', ')}`,
    );
  }
  const baseline = syntheticWatchRecords(seed, BASELINE_N, {}, 0, 100, 'base');
  const current = syntheticWatchRecords(seed + 1, currentN, scenario ? scenario.overrides : {}, BASELINE_N * 100, 100, 'cur');
  return { baseline, current };
}

export function watchScenarioReport(seed: number, name: string): WatchReport {
  const { baseline, current } = watchScenarioStreams(seed, name);
  return watch(baseline, current, makeWatchConfig({ window_ms: DEMO_WINDOW_MS }));
}

/** Writes baseline.jsonl and current.jsonl into `directory`; refuses to overwrite existing files. */
export function writeWatchDemo(
  directory: string,
  seed: number,
  scenario: string = WATCH_CONTROL,
): { baseline: string; current: string; baseline_records: number; current_records: number; scenario: string } {
  const { baseline, current } = watchScenarioStreams(seed, scenario);
  const baselineFile = path.join(directory, 'baseline.jsonl');
  const currentFile = path.join(directory, 'current.jsonl');
  if (fs.existsSync(baselineFile) || fs.existsSync(currentFile)) {
    throw new ValidationError(`refusing to overwrite existing files in '${directory}'`);
  }
  writeJsonlNoOverwrite(baselineFile, baseline);
  writeJsonlNoOverwrite(currentFile, current);
  return {
    baseline: baselineFile,
    current: currentFile,
    baseline_records: baseline.length,
    current_records: current.length,
    scenario,
  };
}

export interface WatchCheck {
  name: string;
  passed: boolean;
}

export interface WatchSelfCheckSummary {
  seed: number;
  scenarios: Record<
    string,
    { verdict: string; failure_modes: string[]; first_warn_window: number | null; first_alert_window: number | null }
  >;
  checks: WatchCheck[];
  all_passed: boolean;
  scope: string;
}

/**
 * Finite check on seeded synthetic data: the control stream raises no alert, each injected fault gives an alert
 * naming its failure mode, a rerun is identical, a file round trip is lossless, a tiny window is
 * insufficient_data and a duplicate request_id is rejected. The control check asserts "no alert" (a warning is
 * possible by chance at the warn thresholds); it does not assert "no warning".
 */
export function runWatchSelfCheck(seed = 17): WatchSelfCheckSummary {
  const scenarios: WatchSelfCheckSummary['scenarios'] = {};
  const checks: WatchCheck[] = [];
  const reports: Record<string, WatchReport> = {};
  for (const name of [WATCH_CONTROL, ...Object.keys(WATCH_SCENARIOS)]) {
    const report = watchScenarioReport(seed, name);
    reports[name] = report;
    scenarios[name] = {
      verdict: report.verdict,
      failure_modes: report.failure_modes,
      first_warn_window: report.first_warn_window,
      first_alert_window: report.first_alert_window,
    };
  }
  checks.push({
    name: 'control_raises_no_alert',
    passed: reports[WATCH_CONTROL].verdict === 'ok' || reports[WATCH_CONTROL].verdict === 'warn',
  });
  for (const [name, scenario] of Object.entries(WATCH_SCENARIOS)) {
    const report = reports[name];
    checks.push({
      name: `${name}_alert_names_failure_mode`,
      passed: report.verdict === 'alert' && report.failure_modes.includes(scenario.expect_failure_mode),
    });
  }
  const again = watchScenarioReport(seed, 'latency_regression');
  checks.push({
    name: 'rerun_is_identical',
    passed: JSON.stringify(again) === JSON.stringify(reports.latency_regression),
  });

  const { baseline, current } = watchScenarioStreams(seed, WATCH_CONTROL);
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'tracewatch-'));
  try {
    const file = path.join(directory, 'current.jsonl');
    writeJsonlNoOverwrite(file, current);
    const reloaded = loadWatchJsonl(file, 'current');
    checks.push({
      name: 'file_roundtrip_identical',
      passed: JSON.stringify(reloaded) === JSON.stringify(validateWatchRecords(current, 'current')),
    });
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }

  const tiny = watch(baseline, current.slice(0, 10), makeWatchConfig());
  checks.push({ name: 'tiny_window_is_insufficient_data', passed: tiny.verdict === 'insufficient_data' && tiny.findings.length === 0 });

  let duplicateRejected = false;
  const line = JSON.stringify(current[0]);
  try {
    parseWatchJsonl(`${line}\n${line}\n`, 'dup');
  } catch (error) {
    duplicateRejected = error instanceof ValidationError && /duplicate request_id/.test(error.message);
  }
  checks.push({ name: 'duplicate_request_id_rejected', passed: duplicateRejected });

  return {
    seed,
    scenarios,
    checks,
    all_passed: checks.every((c) => c.passed),
    scope: WATCH_SCOPE,
  };
}
