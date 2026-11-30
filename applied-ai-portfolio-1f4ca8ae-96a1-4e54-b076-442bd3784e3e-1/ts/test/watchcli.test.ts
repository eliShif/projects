import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { removeDir, tempDir } from './helpers';

const WATCH_CLI = path.resolve(__dirname, '..', 'src', 'watchcli.js');

function runWatch(args: string[]): { status: number | null; stdout: string; stderr: string } {
  const done = spawnSync(process.execPath, [WATCH_CLI, ...args], { encoding: 'utf8' });
  return { status: done.status, stdout: done.stdout, stderr: done.stderr };
}

interface ReplayOutput {
  verdict: string;
  failure_modes: string[];
  first_warn_window: number | null;
  first_alert_window: number | null;
  windows: Array<{ count: number; verdict: string }>;
}

function withDemo(scenario: string, body: (dir: string, baseline: string, current: string) => void): void {
  const dir = tempDir('tracewatch-cli-');
  try {
    const target = path.join(dir, 'demo');
    const written = runWatch(['--write-demo', target, '--scenario', scenario, '--seed', '17']);
    assert.equal(written.status, 0, written.stderr);
    body(dir, path.join(target, 'baseline.jsonl'), path.join(target, 'current.jsonl'));
  } finally {
    removeDir(dir);
  }
}

test('selfcheck passes every check and prints a JSON summary', () => {
  const done = runWatch(['--selfcheck', '--seed', '17']);
  assert.equal(done.status, 0, `${done.stdout}\n${done.stderr}`);
  const summary = JSON.parse(done.stdout) as { all_passed: boolean; checks: Array<{ name: string; passed: boolean }> };
  assert.equal(summary.all_passed, true);
  assert.equal(summary.checks.length, 11);
  assert.ok(summary.checks.every((c) => c.passed), JSON.stringify(summary.checks.filter((c) => !c.passed)));
});

test('bad arguments exit with code 2', () => {
  assert.equal(runWatch([]).status, 2);
  assert.equal(runWatch(['--selfcheck', '--seed', '1.5']).status, 2);
  assert.equal(runWatch(['--selfcheck', '--write-demo', '/tmp/never-written']).status, 2);
  assert.equal(runWatch(['--selfcheck', '--unknown-flag']).status, 2);
  assert.equal(runWatch(['--baseline', '/nonexistent/baseline.jsonl']).status, 2);
  assert.equal(runWatch(['--baseline', '/nonexistent/a.jsonl', '--current', '/nonexistent/b.jsonl']).status, 2);
});

test('write-demo creates two files, refuses to write them again and rejects unknown scenarios', () => {
  const dir = tempDir('tracewatch-cli-');
  try {
    const target = path.join(dir, 'demo');
    assert.equal(runWatch(['--write-demo', target]).status, 0);
    assert.ok(fs.statSync(path.join(target, 'baseline.jsonl')).size > 0);
    assert.ok(fs.statSync(path.join(target, 'current.jsonl')).size > 0);
    const again = runWatch(['--write-demo', target]);
    assert.equal(again.status, 2);
    assert.match(again.stderr, /refusing to overwrite/);
    const unknown = runWatch(['--write-demo', path.join(dir, 'other'), '--scenario', 'no_such_scenario']);
    assert.equal(unknown.status, 2);
    assert.match(unknown.stderr, /unknown scenario/);
  } finally {
    removeDir(dir);
  }
});

test('replay of the control demo raises no alert', () => {
  withDemo('control_same_distribution', (_dir, baseline, current) => {
    const done = runWatch(['--baseline', baseline, '--current', current, '--window-ms', '20000']);
    assert.ok(done.status === 0 || done.status === 4, `${done.status}: ${done.stderr}`);
    const report = JSON.parse(done.stdout) as ReplayOutput;
    assert.ok(report.verdict === 'ok' || report.verdict === 'warn');
    assert.equal(report.first_alert_window, null);
    assert.equal(report.windows.length, 3);
  });
});

test('replay of a latency regression exits 3 and names the failure mode', () => {
  withDemo('latency_regression', (_dir, baseline, current) => {
    const done = runWatch(['--baseline', baseline, '--current', current, '--window-ms', '20000']);
    assert.equal(done.status, 3, done.stderr);
    const report = JSON.parse(done.stdout) as ReplayOutput;
    assert.equal(report.verdict, 'alert');
    assert.ok(report.failure_modes.includes('latency_regression'));
    assert.equal(report.first_alert_window, 0);
  });
});

test('a window minimum above the data size gives exit 5 (insufficient_data)', () => {
  withDemo('error_surge', (_dir, baseline, current) => {
    const done = runWatch(['--baseline', baseline, '--current', current, '--min-window', '100000']);
    assert.equal(done.status, 5, done.stderr);
    const report = JSON.parse(done.stdout) as ReplayOutput;
    assert.equal(report.verdict, 'insufficient_data');
    assert.equal(runWatch(['--baseline', baseline, '--current', current, '--window-ms', 'abc']).status, 2);
    assert.equal(runWatch(['--baseline', baseline, '--current', current, '--window-ms', '0']).status, 2);
  });
});

test('trace files with a duplicate request_id or an unknown key are rejected with a line number', () => {
  withDemo('control_same_distribution', (dir, baseline, current) => {
    const lines = fs.readFileSync(current, 'utf8').trim().split('\n');
    const duplicated = path.join(dir, 'duplicated.jsonl');
    fs.writeFileSync(duplicated, `${lines[0]}\n${lines[1]}\n${lines[0]}\n`);
    const dup = runWatch(['--baseline', baseline, '--current', duplicated]);
    assert.equal(dup.status, 2);
    assert.match(dup.stderr, /current: line 3: duplicate request_id/);
    const extra = path.join(dir, 'extra.jsonl');
    fs.writeFileSync(extra, `${JSON.stringify({ ...(JSON.parse(lines[0]) as object), prompt_text: 'x' })}\n`);
    const unknown = runWatch(['--baseline', baseline, '--current', extra]);
    assert.equal(unknown.status, 2);
    assert.match(unknown.stderr, /current: line 1: unknown key 'prompt_text'/);
  });
});
