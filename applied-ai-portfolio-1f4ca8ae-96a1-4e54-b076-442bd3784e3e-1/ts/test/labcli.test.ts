import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { removeDir, tempDir } from './helpers';

const LAB_CLI = path.resolve(__dirname, '..', 'src', 'labcli.js');

function runLab(args: string[]): { status: number | null; stdout: string; stderr: string } {
  const done = spawnSync(process.execPath, [LAB_CLI, ...args], { encoding: 'utf8' });
  return { status: done.status, stdout: done.stdout, stderr: done.stderr };
}

function withDemo(body: (dir: string, files: { specs: string; annotations: string; feedback: string }) => void): void {
  const dir = tempDir('promptlab-cli-');
  try {
    const target = path.join(dir, 'demo');
    const written = runLab(['--write-demo', target, '--seed', '17']);
    assert.equal(written.status, 0, written.stderr);
    body(dir, {
      specs: path.join(target, 'specs.jsonl'),
      annotations: path.join(target, 'annotations.jsonl'),
      feedback: path.join(target, 'feedback.jsonl'),
    });
  } finally {
    removeDir(dir);
  }
}

test('selfcheck passes every check and prints a JSON summary', () => {
  const done = runLab(['--selfcheck', '--seed', '17']);
  assert.equal(done.status, 0, `${done.stdout}\n${done.stderr}`);
  const summary = JSON.parse(done.stdout) as { all_passed: boolean; checks: Array<{ name: string; passed: boolean }> };
  assert.equal(summary.all_passed, true);
  assert.equal(summary.checks.length, 10);
  assert.ok(summary.checks.every((c) => c.passed), JSON.stringify(summary.checks.filter((c) => !c.passed)));
});

test('bad arguments exit with code 2', () => {
  assert.equal(runLab([]).status, 2);
  assert.equal(runLab(['--selfcheck', '--seed', '1.5']).status, 2);
  assert.equal(runLab(['--selfcheck', '--write-demo', '/tmp/never-written']).status, 2);
  assert.equal(runLab(['--selfcheck', '--unknown-flag']).status, 2);
  assert.equal(runLab(['--clean', '/nonexistent/feedback.jsonl']).status, 2);
});

test('write-demo creates three files and refuses to write them again', () => {
  withDemo((dir, files) => {
    for (const file of Object.values(files)) {
      assert.ok(fs.statSync(file).size > 0, file);
    }
    const again = runLab(['--write-demo', path.join(dir, 'demo')]);
    assert.equal(again.status, 2);
    assert.match(again.stderr, /refusing to overwrite/);
  });
});

test('compile writes prompts once and rejects bad versions and bad spec files', () => {
  withDemo((dir, files) => {
    const out = path.join(dir, 'prompts.jsonl');
    const ok = runLab(['--compile', files.specs, '--version', 'v2_structured', '--out', out]);
    assert.equal(ok.status, 0, ok.stderr);
    assert.equal(fs.readFileSync(out, 'utf8').trim().split('\n').length, 80);
    assert.equal(runLab(['--compile', files.specs, '--version', 'v2_structured', '--out', out]).status, 2);
    assert.equal(runLab(['--compile', files.specs, '--version', 'v9']).status, 2);
    assert.equal(runLab(['--compile', files.specs]).status, 2);
    assert.equal(runLab(['--compile', files.specs, '--version', 'v1_plain', '--max-tokens', '4']).status, 2);
    const bad = path.join(dir, 'bad.jsonl');
    fs.writeFileSync(bad, '{"id":"x","subject":"mug","count":0,"colors":[],"style":"photo"}\n');
    const rejected = runLab(['--compile', bad, '--version', 'v1_plain']);
    assert.equal(rejected.status, 2);
    assert.match(rejected.stderr, /spec #1/);
  });
});

test('clean reports exactly the injected defects and writes cleaned events once', () => {
  withDemo((dir, files) => {
    const out = path.join(dir, 'clean.jsonl');
    const done = runLab(['--clean', files.feedback, '--variants', 'v1_plain,v2_structured', '--out', out]);
    assert.equal(done.status, 0, done.stderr);
    const report = JSON.parse(done.stdout) as Record<string, unknown> & { rejected: unknown[] };
    assert.equal(report.rejected.length, 9);
    assert.equal(report.duplicates_removed, 5);
    assert.equal(report.superseded_removed, 4);
    assert.equal(report.multi_arm_users_removed, 3);
    assert.ok(fs.existsSync(out));
    assert.equal(runLab(['--clean', files.feedback, '--variants', 'v1_plain,v2_structured', '--out', out]).status, 2);
    assert.equal(runLab(['--clean', files.feedback, '--variants', 'x,y']).status, 2);
  });
});

test('ab analysis ships the planted improvement and blocks untrustworthy runs', () => {
  withDemo((_dir, files) => {
    const done = runLab(['--ab', files.feedback, '--control', 'v1_plain', '--treatment', 'v2_structured']);
    assert.equal(done.status, 0, done.stderr);
    const parsed = JSON.parse(done.stdout) as { result: { verdict: string; srm_mismatch: boolean } };
    assert.equal(parsed.result.srm_mismatch, false);
    assert.equal(parsed.result.verdict, 'ship_treatment');
    const small = runLab(['--ab', files.feedback, '--control', 'v1_plain', '--treatment', 'v2_structured', '--min-users', '100000']);
    assert.equal(small.status, 3);
    assert.equal(runLab(['--ab', files.feedback, '--control', 'v1_plain']).status, 2);
    assert.equal(runLab(['--ab', files.feedback, '--control', 'v1_plain', '--treatment', 'v1_plain']).status, 2);
  });
});

test('fidelity comparison reports a paired difference and rejects inconsistent files', () => {
  withDemo((dir, files) => {
    const args = ['--fidelity', files.specs, '--annotations', files.annotations, '--control', 'v1_plain', '--treatment', 'v2_structured'];
    const done = runLab(args);
    assert.equal(done.status, 0, done.stderr);
    const parsed = JSON.parse(done.stdout) as { paired: { verdict: string; specs_compared: number }; summary: unknown[] };
    assert.equal(parsed.paired.specs_compared, 80);
    assert.equal(parsed.paired.verdict, 'ship_treatment');
    assert.equal(parsed.summary.length, 2);
    assert.equal(runLab([...args, '--min-specs', '1000']).status, 3);
    assert.equal(runLab(['--fidelity', files.specs, '--control', 'v1_plain', '--treatment', 'v2_structured']).status, 2);
    const stray = path.join(dir, 'stray.jsonl');
    fs.writeFileSync(
      stray,
      `${JSON.stringify({ spec_id: 'nope', variant: 'v1_plain', subject_present: true, subject_count: 1, colors: [], style: 'photo', text: null, elements: [] })}\n`,
    );
    const unknown = runLab(['--fidelity', files.specs, '--annotations', stray, '--control', 'v1_plain', '--treatment', 'v2_structured']);
    assert.equal(unknown.status, 2);
    assert.match(unknown.stderr, /unknown spec/);
  });
});
