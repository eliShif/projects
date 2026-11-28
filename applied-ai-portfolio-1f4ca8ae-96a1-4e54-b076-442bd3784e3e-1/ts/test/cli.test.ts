import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { removeDir, runCli, tempDir } from './helpers';

function withDir(body: (directory: string) => void): void {
  const directory = tempDir();
  try {
    body(directory);
  } finally {
    removeDir(directory);
  }
}

test('the finite self-check passes and reports every check', () => {
  const done = runCli(['--selfcheck', '--seed', '17']);
  assert.equal(done.status, 0, done.stderr);
  const summary = JSON.parse(done.stdout);
  assert.equal(summary.all_passed, true);
  assert.equal(summary.scenarios.control_same_distribution.status, 'ok');
  assert.equal(summary.scenarios.latency_spike.status, 'alert');
  assert.equal(summary.checks.trace_roundtrip_identical, true);
  assert.equal(Object.keys(summary.checks).length, 1 + 2 * 8 + 1);
});

test('a written control fixture replays healthy with exit 0', () => {
  withDir((directory) => {
    const file = path.join(directory, 'control.jsonl');
    const written = runCli(['--write-fixture', file, '--seed', '17']);
    assert.equal(written.status, 0, written.stderr);
    assert.equal(JSON.parse(written.stdout).spans, 2400);
    const replay = runCli(['--replay', file, '--reference-count', '600']);
    assert.equal(replay.status, 0, replay.stderr);
    const result = JSON.parse(replay.stdout);
    assert.equal(result.status, 'ok');
    assert.deepEqual(result.alerts, []);
    assert.equal(result.windows, 3);
  });
});

test('a degraded fixture replays with exit 3 and lists its alerts', () => {
  withDir((directory) => {
    const file = path.join(directory, 'spike.jsonl');
    assert.equal(runCli(['--write-fixture', file, '--scenario', 'latency_spike']).status, 0);
    const replay = runCli(['--replay', file]);
    assert.equal(replay.status, 3, replay.stderr);
    const result = JSON.parse(replay.stdout);
    assert.equal(result.status, 'alert');
    assert.deepEqual(result.alert_kinds, ['latency']);
    assert.ok(result.alerts.length >= 3);
  });
});

test('fixture export refuses to overwrite an existing file', () => {
  withDir((directory) => {
    const file = path.join(directory, 'once.jsonl');
    assert.equal(runCli(['--write-fixture', file]).status, 0);
    const before = fs.readFileSync(file, 'utf8');
    const again = runCli(['--write-fixture', file, '--scenario', 'latency_spike']);
    assert.equal(again.status, 2);
    assert.match(again.stderr, /EEXIST/);
    assert.equal(fs.readFileSync(file, 'utf8'), before);
  });
});

test('invalid input exits with code 2 and a message', () => {
  withDir((directory) => {
    const missing = runCli(['--replay', path.join(directory, 'absent.jsonl')]);
    assert.equal(missing.status, 2);
    assert.match(missing.stderr, /ENOENT/);

    const malformed = path.join(directory, 'malformed.jsonl');
    fs.writeFileSync(malformed, '{"trace_id": 1}\nnot json\n');
    const bad = runCli(['--replay', malformed]);
    assert.equal(bad.status, 2);
    assert.match(bad.stderr, /line 2: invalid JSON/);

    const empty = path.join(directory, 'empty.jsonl');
    fs.writeFileSync(empty, '');
    assert.equal(runCli(['--replay', empty]).status, 2);

    const fixture = path.join(directory, 'fixture.jsonl');
    assert.equal(runCli(['--write-fixture', fixture]).status, 0);
    for (const count of ['0', '1200', '-3', '2.5', 'many']) {
      const done = runCli(['--replay', fixture, '--reference-count', count]);
      assert.equal(done.status, 2, `reference-count ${count}`);
    }
    assert.equal(runCli(['--replay', fixture, '--window-ms', '0']).status, 2);
    assert.equal(runCli(['--replay', fixture, '--window-ms', 'soon']).status, 2);
  });
});

test('bad arguments exit with code 2', () => {
  assert.equal(runCli([]).status, 2);
  assert.equal(runCli(['--bogus']).status, 2);
  assert.equal(runCli(['stray']).status, 2);
  assert.equal(runCli(['--selfcheck', '--replay', 'x.jsonl']).status, 2);
  assert.equal(runCli(['--selfcheck', '--seed', 'abc']).status, 2);
  assert.equal(runCli(['--selfcheck', '--seed', '1.5']).status, 2);
  const unknown = runCli(['--write-fixture', path.join(tempDir(), 'x.jsonl'), '--scenario', 'nope']);
  assert.equal(unknown.status, 2);
  assert.match(unknown.stderr, /unknown scenario/);
});
