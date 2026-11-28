/**
 * Seeded synthetic request streams with injectable faults, plus the finite self-check used as the smoke run.
 *
 * The generator is a small deterministic PRNG, not a model of real traffic. Fault scenarios mirror
 * `SCENARIOS` in `portfolio/llm_quality_ops.py`; detection of them shows that the detectors work on those
 * designed shifts and says nothing about real-world detection rates or delay.
 */
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

import { makeConfig, monitor, MonitorReport, SCOPE } from './monitor';
import { isNum, ValidationError } from './stats';
import {
  exportTracesJsonl,
  loadTracesJsonl,
  RequestRecord,
  recordsFromSpans,
  spansFromRecords,
  validateRecord,
} from './traces';

export interface StreamParams {
  latency_median_ms: number;
  latency_sigma: number;
  input_tokens_mean: number;
  output_tokens_mean: number;
  retrieval_mean: number;
  invalid_citation_rate: number;
  ungrounded_rate: number;
  abstain_rate: number;
  invalid_format_rate: number;
}

export const DEFAULT_STREAM: StreamParams = {
  latency_median_ms: 120,
  latency_sigma: 0.25,
  input_tokens_mean: 300,
  output_tokens_mean: 40,
  retrieval_mean: 0.6,
  invalid_citation_rate: 0.02,
  ungrounded_rate: 0.03,
  abstain_rate: 0.2,
  invalid_format_rate: 0.01,
};

function seedToUint32(seed: number): number {
  return createHash('sha256').update(`llmops-ts|${seed}`).digest().readUInt32BE(0);
}

function mulberry32(initial: number): () => number {
  let a = initial >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Seeded synthetic request stream; fault injection is done by overriding parameters. */
export function syntheticRecords(
  seed: number,
  n: number,
  overrides: Partial<StreamParams> = {},
  startMs = 0,
  intervalMs = 100,
): RequestRecord[] {
  if (!Number.isInteger(seed)) {
    throw new ValidationError('seed must be an integer');
  }
  if (!Number.isInteger(n) || n < 1) {
    throw new ValidationError('n must be a positive integer');
  }
  const p: StreamParams = { ...DEFAULT_STREAM, ...overrides };
  for (const key of ['invalid_citation_rate', 'ungrounded_rate', 'abstain_rate', 'invalid_format_rate'] as const) {
    if (!isNum(p[key]) || p[key] < 0 || p[key] > 1) {
      throw new ValidationError(`${key} must be within [0, 1]`);
    }
  }
  for (const key of ['latency_median_ms', 'input_tokens_mean', 'output_tokens_mean'] as const) {
    if (!isNum(p[key]) || p[key] <= 0) {
      throw new ValidationError(`${key} must be a positive number`);
    }
  }
  if (!isNum(p.latency_sigma) || p.latency_sigma < 0 || !isNum(p.retrieval_mean)) {
    throw new ValidationError('latency_sigma and retrieval_mean must be finite numbers (sigma >= 0)');
  }
  if (!isNum(startMs) || startMs < 0 || !isNum(intervalMs) || intervalMs <= 0) {
    throw new ValidationError('startMs must be >= 0 and intervalMs > 0');
  }
  const rng = mulberry32(seedToUint32(seed));
  const normal = (): number => {
    const u1 = 1 - rng();
    const u2 = rng();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
  };
  const records: RequestRecord[] = [];
  for (let i = 0; i < n; i += 1) {
    const latency = p.latency_median_ms * Math.exp(p.latency_sigma * normal());
    const input = Math.max(1, Math.round(p.input_tokens_mean + 0.15 * p.input_tokens_mean * normal()));
    const output = Math.max(1, Math.round(p.output_tokens_mean + 0.15 * p.output_tokens_mean * normal()));
    const retrieval = Math.min(1, Math.max(0, p.retrieval_mean + 0.1 * normal()));
    records.push({
      ts_ms: startMs + i * intervalMs,
      latency_ms: latency,
      input_tokens: input,
      output_tokens: output,
      retrieval_score: retrieval,
      invalid_citation: rng() < p.invalid_citation_rate,
      ungrounded: rng() < p.ungrounded_rate,
      abstained: rng() < p.abstain_rate,
      invalid_format: rng() < p.invalid_format_rate,
    });
  }
  return records;
}

export interface Scenario {
  overrides: Partial<StreamParams>;
  expect: { kind: string; metric: string };
}

export const SCENARIOS: Record<string, Scenario> = {
  latency_spike: { overrides: { latency_median_ms: 300 }, expect: { kind: 'latency', metric: 'p95_ms' } },
  invalid_citation_surge: {
    overrides: { invalid_citation_rate: 0.3 },
    expect: { kind: 'hallucination_proxy', metric: 'invalid_citation_rate' },
  },
  ungrounded_surge: {
    overrides: { ungrounded_rate: 0.25 },
    expect: { kind: 'hallucination_proxy', metric: 'ungrounded_rate' },
  },
  format_failures: { overrides: { invalid_format_rate: 0.2 }, expect: { kind: 'format', metric: 'invalid_format_rate' } },
  abstention_surge: { overrides: { abstain_rate: 0.5 }, expect: { kind: 'abstention', metric: 'abstention_rate' } },
  abstention_collapse: { overrides: { abstain_rate: 0 }, expect: { kind: 'abstention', metric: 'abstention_rate' } },
  input_length_drift: { overrides: { input_tokens_mean: 450 }, expect: { kind: 'drift', metric: 'psi:input_tokens' } },
  retrieval_score_drift: {
    overrides: { retrieval_mean: 0.35 },
    expect: { kind: 'drift', metric: 'psi:retrieval_score' },
  },
};

export const REFERENCE_N = 600;
export const CURRENT_N = 600;
export const CONTROL = 'control_same_distribution';

export interface ScenarioStream {
  reference: RequestRecord[];
  current: RequestRecord[];
  all: RequestRecord[];
}

/** Reference stream plus a current stream with the named fault ("control_same_distribution" has none). */
export function scenarioStream(seed: number, name: string, currentN = CURRENT_N): ScenarioStream {
  const scenario = SCENARIOS[name];
  if (name !== CONTROL && scenario === undefined) {
    throw new ValidationError(`unknown scenario '${name}'; known: ${[CONTROL, ...Object.keys(SCENARIOS)].join(', ')}`);
  }
  const reference = syntheticRecords(seed, REFERENCE_N);
  const current = syntheticRecords(seed + 1, currentN, scenario ? scenario.overrides : {}, REFERENCE_N * 100);
  return { reference, current, all: [...reference, ...current] };
}

export function scenarioReport(seed: number, name: string): MonitorReport {
  const { reference, current } = scenarioStream(seed, name);
  return monitor(reference, current, makeConfig());
}

function detected(report: MonitorReport, kind: string, metric: string): boolean {
  return report.alerts.some((a) => a.kind === kind && a.metric === metric);
}

function windowsWith(report: MonitorReport, kind: string, metric: string): number {
  return new Set(report.alerts.filter((a) => a.kind === kind && a.metric === metric).map((a) => a.window_index)).size;
}

export interface SelfCheckSummary {
  seed: number;
  reference_records: number;
  current_records: number;
  scenarios: Record<string, { status: string; windows: number; alerts: { window_index: number; kind: string; metric: string; direction: string }[] }>;
  checks: Record<string, boolean>;
  all_passed: boolean;
  scope: string;
}

/** Finite check: control stream quiet, every injected fault detected in every window, trace round trip identical. */
export function runSelfCheck(seed = 17): SelfCheckSummary {
  const scenarios: SelfCheckSummary['scenarios'] = {};
  const checks: Record<string, boolean> = {};
  const reports: Record<string, MonitorReport> = {};
  for (const name of [CONTROL, ...Object.keys(SCENARIOS)]) {
    const report = scenarioReport(seed, name);
    reports[name] = report;
    scenarios[name] = {
      status: report.status,
      windows: report.windows.length,
      alerts: report.alerts.map((a) => ({
        window_index: a.window_index,
        kind: a.kind,
        metric: a.metric,
        direction: a.direction,
      })),
    };
  }
  checks.control_has_no_alerts = reports[CONTROL].status === 'ok';
  for (const [name, scenario] of Object.entries(SCENARIOS)) {
    const report = reports[name];
    checks[`${name}_detected`] = detected(report, scenario.expect.kind, scenario.expect.metric);
    checks[`${name}_detected_in_every_window`] =
      windowsWith(report, scenario.expect.kind, scenario.expect.metric) === report.windows.length;
  }
  const { all } = scenarioStream(seed, CONTROL);
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'llmops-ts-'));
  try {
    const file = path.join(directory, 'traces.jsonl');
    const spans = spansFromRecords(all, `selfcheck-${seed}`);
    const exported = exportTracesJsonl(spans, file);
    const reloaded = loadTracesJsonl(file);
    const records = recordsFromSpans(reloaded);
    checks.trace_roundtrip_identical =
      exported === spans.length &&
      reloaded.length === spans.length &&
      JSON.stringify(records) === JSON.stringify(all.map((r) => validateRecord(r)));
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
  return {
    seed,
    reference_records: REFERENCE_N,
    current_records: CURRENT_N,
    scenarios,
    checks,
    all_passed: Object.values(checks).every(Boolean),
    scope: SCOPE,
  };
}
