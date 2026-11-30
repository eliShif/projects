import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { cleanFeedback, cleanFeedbackFile, writeCleanedFeedback } from '../src/feedback';
import { ValidationError } from '../src/stats';
import { removeDir, tempDir } from './helpers';

const VARIANTS = ['A', 'B'];

function line(overrides: Record<string, unknown> = {}, remove: string[] = []): string {
  const base: Record<string, unknown> = { event_id: 'e1', user_id: 'u1', spec_id: 's1', variant: 'A', rating: 'up', ts_ms: 1, ...overrides };
  for (const key of remove) {
    delete base[key];
  }
  return JSON.stringify(base);
}

test('valid events are kept in file order and extra fields are not copied', () => {
  const text = [
    line({ event_id: 'e1', comment: 'free text that must not be kept' }),
    line({ event_id: 'e2', user_id: 'u2', variant: 'B', rating: 'down', ts_ms: 2 }),
  ].join('\n');
  const report = cleanFeedback(text, { variants: VARIANTS });
  assert.equal(report.total_lines, 2);
  assert.equal(report.kept, 2);
  assert.deepEqual(report.events.map((e) => e.event_id), ['e1', 'e2']);
  assert.deepEqual(Object.keys(report.events[0]).sort(), ['event_id', 'rating', 'spec_id', 'ts_ms', 'user_id', 'variant']);
  assert.equal(report.rejected.length, 0);
});

test('every kind of invalid line is rejected with its reason and line number', () => {
  const lines = [
    line(),
    '{not json',
    '[]',
    '123',
    line({ event_id: 'e5' }, ['user_id']),
    line({ event_id: 'e6', spec_id: null }),
    line({ event_id: 'bad id' }),
    line({ event_id: 'e8', rating: 'meh' }),
    line({ event_id: 'e9', rating: 1 }),
    line({ event_id: 'e10', ts_ms: -5 }),
    line({ event_id: 'e11', ts_ms: '5' }),
    line({ event_id: 'e12', variant: 'Z' }),
    line({ event_id: 'e13', user_id: 5 }),
  ];
  const report = cleanFeedback(lines.join('\n'), { variants: VARIANTS, maxRejectRatio: 1 });
  assert.equal(report.kept, 1);
  assert.deepEqual(
    report.rejected.map((r) => [r.line, r.reason]),
    [
      [2, 'invalid_json'],
      [3, 'not_object'],
      [4, 'not_object'],
      [5, 'missing_field:user_id'],
      [6, 'missing_field:spec_id'],
      [7, 'bad_type:event_id'],
      [8, 'bad_rating'],
      [9, 'bad_rating'],
      [10, 'bad_ts'],
      [11, 'bad_ts'],
      [12, 'unknown_variant'],
      [13, 'bad_type:user_id'],
    ],
  );
  assert.equal(report.reject_reasons.bad_rating, 2);
  assert.equal(report.reject_reasons.not_object, 2);
});

test('identical repeats are removed and conflicting repeats are rejected', () => {
  const text = [line(), line(), line({ rating: 'down' })].join('\n');
  const report = cleanFeedback(text, { variants: VARIANTS, maxRejectRatio: 1 });
  assert.equal(report.duplicates_removed, 1);
  assert.equal(report.reject_reasons.conflicting_event_id, 1);
  assert.equal(report.kept, 1);
  assert.equal(report.events[0].rating, 'up');
});

test('users seen under both variants are removed unless that rule is switched off', () => {
  const text = [
    line({ event_id: 'e1', user_id: 'u1', variant: 'A' }),
    line({ event_id: 'e2', user_id: 'u1', spec_id: 's2', variant: 'B' }),
    line({ event_id: 'e3', user_id: 'u2', variant: 'B' }),
  ].join('\n');
  const report = cleanFeedback(text, { variants: VARIANTS });
  assert.equal(report.multi_arm_users_removed, 1);
  assert.equal(report.multi_arm_events_removed, 2);
  assert.deepEqual(report.events.map((e) => e.event_id), ['e3']);
  const kept = cleanFeedback(text, { variants: VARIANTS, dropMultiArmUsers: false });
  assert.equal(kept.kept, 3);
  assert.equal(kept.multi_arm_users_removed, 0);
});

test('several events for one user, spec and variant collapse to the latest', () => {
  const text = [
    line({ event_id: 'a1', spec_id: 'sa', ts_ms: 10, rating: 'up' }),
    line({ event_id: 'a2', spec_id: 'sa', ts_ms: 20, rating: 'down' }),
    line({ event_id: 'b1', spec_id: 'sb', ts_ms: 30, rating: 'up' }),
    line({ event_id: 'b2', spec_id: 'sb', ts_ms: 5, rating: 'down' }),
    line({ event_id: 'c1', spec_id: 'sc', ts_ms: 7, rating: 'up' }),
    line({ event_id: 'c2', spec_id: 'sc', ts_ms: 7, rating: 'down' }),
  ].join('\n');
  const report = cleanFeedback(text, { variants: VARIANTS });
  assert.equal(report.superseded_removed, 3);
  assert.deepEqual(report.events.map((e) => e.event_id), ['a2', 'b1', 'c2']);
});

test('blank lines and CRLF line endings are tolerated and not counted', () => {
  const text = `${line({ event_id: 'e1' })}\r\n\r\n   \r\n${line({ event_id: 'e2', user_id: 'u2' })}\r\n`;
  const report = cleanFeedback(text, { variants: VARIANTS });
  assert.equal(report.total_lines, 2);
  assert.equal(report.kept, 2);
});

test('a mostly broken file is refused unless the limit is raised', () => {
  const text = [line(), 'not json'].join('\n');
  assert.throws(() => cleanFeedback(text, { variants: VARIANTS }), /1 of 2 lines rejected/);
  assert.equal(cleanFeedback(text, { variants: VARIANTS, maxRejectRatio: 0.5 }).kept, 1);
});

test('empty input and invalid options are rejected', () => {
  assert.throws(() => cleanFeedback('', { variants: VARIANTS }), ValidationError);
  assert.throws(() => cleanFeedback('  \n\n', { variants: VARIANTS }), ValidationError);
  assert.throws(() => cleanFeedback(line(), { variants: ['A'] }), ValidationError);
  assert.throws(() => cleanFeedback(line(), { variants: ['A', 'A'] }), ValidationError);
  assert.throws(() => cleanFeedback(line(), { variants: VARIANTS, maxRejectRatio: 2 }), ValidationError);
  assert.throws(() => cleanFeedback(line(), { variants: VARIANTS, maxRejectRatio: Number.NaN }), ValidationError);
});

test('files are read strictly and cleaned output is written without overwriting', () => {
  const dir = tempDir();
  try {
    assert.throws(() => cleanFeedbackFile(path.join(dir, 'missing.jsonl'), { variants: VARIANTS }), /cannot read/);
    const input = path.join(dir, 'in.jsonl');
    fs.writeFileSync(input, `${line({ event_id: 'e1' })}\n${line({ event_id: 'e2', user_id: 'u2' })}\n`);
    const report = cleanFeedbackFile(input, { variants: VARIANTS });
    const out = path.join(dir, 'clean.jsonl');
    assert.equal(writeCleanedFeedback(out, report.events), 2);
    const reread = fs.readFileSync(out, 'utf8').trim().split('\n').map((l) => JSON.parse(l) as unknown);
    assert.deepEqual(reread, report.events);
    assert.throws(() => writeCleanedFeedback(out, report.events), /refusing to overwrite/);
  } finally {
    removeDir(dir);
  }
});
