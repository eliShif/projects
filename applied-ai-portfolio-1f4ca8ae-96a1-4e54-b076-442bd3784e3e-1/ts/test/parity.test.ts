/**
 * Parity between this TypeScript monitor and the Python reference (`portfolio.llm_quality_ops --replay`).
 *
 * Each test writes a trace file with the TypeScript exporter, replays it with both implementations and
 * compares status, window count, alert kinds and every alert (window, kind, metric, direction, observed and
 * threshold within a relative 1e-9). The Python side is the existing, unmodified module.
 *
 * The tests fail when the Python interpreter is missing. Set LLMOPS_SKIP_PARITY=1 to skip them explicitly
 * (they are then reported as skipped, not passed), or LLMOPS_PYTHON to point at another interpreter.
 */
import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { replayTraceFile, ReplayResult } from '../src/replay';
import { CONTROL, scenarioStream, SCENARIOS } from '../src/synthetic';
import { exportTracesJsonl, spansFromRecords } from '../src/traces';
import { parityEnabled, pythonPath, removeDir, REPO_ROOT, tempDir } from './helpers';

interface PythonRun {
  status: number | null;
  stdout: string;
  stderr: string;
}

function runPython(file: string, referenceCount: number, windowMs?: number): PythonRun {
  const args = ['-m', 'portfolio.llm_quality_ops', '--replay', file, '--reference-count', String(referenceCount)];
  if (windowMs !== undefined) {
    args.push('--window-ms', String(windowMs));
  }
  const done = spawnSync(pythonPath(), args, { cwd: REPO_ROOT, encoding: 'utf8', timeout: 180000 });
  return { status: done.status, stdout: done.stdout, stderr: done.stderr };
}

function relativelyClose(a: number, b: number, label: string): void {
  const scale = Math.max(1, Math.abs(a), Math.abs(b));
  assert.ok(Math.abs(a - b) <= 1e-9 * scale, `${label}: ${a} vs ${b}`);
}

function assertSame(ts: ReplayResult, python: PythonRun, label: string): void {
  assert.ok(python.status === 0 || python.status === 3, `${label}: python exited ${python.status}: ${python.stderr}`);
  const reference = JSON.parse(python.stdout) as ReplayResult;
  assert.equal(python.status, ts.status === 'alert' ? 3 : 0, `${label}: exit code`);
  assert.equal(ts.status, reference.status, `${label}: status`);
  assert.equal(ts.windows, reference.windows, `${label}: windows`);
  assert.deepEqual(ts.alert_kinds, reference.alert_kinds, `${label}: alert kinds`);
  assert.equal(ts.alerts.length, reference.alerts.length, `${label}: alert count`);
  ts.alerts.forEach((alert, i) => {
    const other = reference.alerts[i];
    assert.equal(alert.window_index, other.window_index, `${label}[${i}]: window`);
    assert.equal(alert.kind, other.kind, `${label}[${i}]: kind`);
    assert.equal(alert.metric, other.metric, `${label}[${i}]: metric`);
    assert.equal(alert.direction, other.direction, `${label}[${i}]: direction`);
    relativelyClose(alert.observed, other.observed, `${label}[${i}] observed`);
    relativelyClose(alert.threshold, other.threshold, `${label}[${i}] threshold`);
  });
}

const options = parityEnabled() ? {} : { skip: 'LLMOPS_SKIP_PARITY=1' };

function ensurePython(): void {
  assert.ok(
    fs.existsSync(pythonPath()),
    `Python interpreter not found at ${pythonPath()}; create .venv (see README) or set LLMOPS_PYTHON`,
  );
}

function withFixture(name: string, currentN: number, body: (file: string) => void, seed = 17): void {
  const directory = tempDir();
  try {
    const file = path.join(directory, `${name}.jsonl`);
    const { all } = scenarioStream(seed, name, currentN);
    exportTracesJsonl(spansFromRecords(all, `parity-${name}`), file);
    body(file);
  } finally {
    removeDir(directory);
  }
}

test('the control stream and every injected fault give the same alerts in both implementations', options, () => {
  ensurePython();
  for (const name of [CONTROL, ...Object.keys(SCENARIOS)]) {
    withFixture(name, 600, (file) => {
      assertSame(replayTraceFile(file, 600), runPython(file, 600), name);
    });
  }
});

test('parity holds for other seeds', options, () => {
  ensurePython();
  for (const seed of [3, 29]) {
    for (const name of [CONTROL, 'abstention_collapse', 'retrieval_score_drift']) {
      withFixture(
        name,
        600,
        (file) => assertSame(replayTraceFile(file, 600), runPython(file, 600), `${name}@${seed}`),
        seed,
      );
    }
  }
});

test('parity holds with a short trailing window and a custom window length', options, () => {
  ensurePython();
  withFixture('latency_spike', 620, (file) => {
    const ts = replayTraceFile(file, 600);
    assert.equal(ts.windows, 4);
    assertSame(ts, runPython(file, 600), 'trailing window');
  });
  withFixture('input_length_drift', 600, (file) => {
    const ts = replayTraceFile(file, 600, 10000);
    assert.equal(ts.windows, 6);
    assertSame(ts, runPython(file, 600, 10000), 'window 10000');
  });
});

test('both implementations reject the same invalid trace files with exit code 2', options, () => {
  ensurePython();
  const directory = tempDir();
  try {
    const { all } = scenarioStream(17, CONTROL);
    const spans = spansFromRecords(all, 'invalid');
    const variants: Record<string, string[]> = {
      duplicate_span: [...spans, spans[0]].map((s) => JSON.stringify(s)),
      orphan_parent: spans.map((s, i) => JSON.stringify(i === 1 ? { ...s, parent_span_id: 'missing' } : s)),
      bad_status: spans.map((s, i) => JSON.stringify(i === 0 ? { ...s, status: 'maybe' } : s)),
      negative_duration: spans.map((s, i) => JSON.stringify(i === 0 ? { ...s, duration_ms: -1 } : s)),
      not_json: [...spans.slice(0, 4).map((s) => JSON.stringify(s)), '{broken'],
    };
    for (const [name, lines] of Object.entries(variants)) {
      const file = path.join(directory, `${name}.jsonl`);
      fs.writeFileSync(file, `${lines.join('\n')}\n`);
      const python = runPython(file, 600);
      assert.equal(python.status, 2, `${name}: python exit ${python.status}`);
      assert.throws(() => replayTraceFile(file, 600), (error: unknown) => error instanceof Error, name);
    }
  } finally {
    removeDir(directory);
  }
});
