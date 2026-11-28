import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { ValidationError } from '../src/stats';
import { syntheticRecords } from '../src/synthetic';
import {
  exportTracesJsonl,
  GENERATE_SPAN,
  loadTracesJsonl,
  parseTracesJsonl,
  recordsFromSpans,
  REQUEST_SPAN,
  requestSpans,
  Span,
  spansFromRecords,
  validateRecord,
  validateSpans,
} from '../src/traces';
import { removeDir, tempDir } from './helpers';

function goodSpans(): Span[] {
  return spansFromRecords(syntheticRecords(3, 4), 'unit');
}

function jsonl(spans: unknown[]): string {
  return spans.map((s) => JSON.stringify(s)).join('\n') + '\n';
}

test('request spans form a root and a linked child, and flag format failures as errors', () => {
  const [root, child] = requestSpans('k', 10, 25, { input_tokens: 7, output_tokens: 3, invalid_format: true }, 'm', true);
  assert.equal(root.name, REQUEST_SPAN);
  assert.equal(child.name, GENERATE_SPAN);
  assert.equal(root.parent_span_id, null);
  assert.equal(child.parent_span_id, root.span_id);
  assert.equal(root.trace_id, child.trace_id);
  assert.equal(root.status, 'error');
  assert.equal(child.status, 'ok');
  assert.equal(root.attributes.simulated, true);
  const again = requestSpans('k', 10, 25, { input_tokens: 7, output_tokens: 3, invalid_format: true }, 'm', true);
  assert.deepEqual(again, [root, child]);
});

test('export then load reproduces the spans and the monitor records', () => {
  const directory = tempDir();
  try {
    const records = syntheticRecords(5, 25);
    const spans = spansFromRecords(records, 'roundtrip');
    const file = path.join(directory, 'nested', 'traces.jsonl');
    assert.equal(exportTracesJsonl(spans, file), 50);
    const loaded = loadTracesJsonl(file);
    assert.deepEqual(loaded, spans);
    assert.deepEqual(recordsFromSpans(loaded), records.map((r) => validateRecord(r)));
  } finally {
    removeDir(directory);
  }
});

test('export refuses to overwrite an existing file and leaves it unchanged', () => {
  const directory = tempDir();
  try {
    const file = path.join(directory, 'traces.jsonl');
    exportTracesJsonl(goodSpans(), file);
    const before = fs.readFileSync(file, 'utf8');
    assert.throws(() => exportTracesJsonl(goodSpans().slice(0, 2), file), /EEXIST/);
    assert.equal(fs.readFileSync(file, 'utf8'), before);
  } finally {
    removeDir(directory);
  }
});

test('invalid spans are never written', () => {
  const directory = tempDir();
  try {
    const file = path.join(directory, 'bad.jsonl');
    const spans = goodSpans();
    spans[1] = { ...spans[1], parent_span_id: 'missing' };
    assert.throws(() => exportTracesJsonl(spans, file), ValidationError);
    assert.throws(() => exportTracesJsonl([], file), ValidationError);
    assert.equal(fs.existsSync(file), false);
  } finally {
    removeDir(directory);
  }
});

test('non-finite numbers cannot be exported', () => {
  const directory = tempDir();
  try {
    const file = path.join(directory, 'nan.jsonl');
    const spans = goodSpans();
    spans[0] = { ...spans[0], attributes: { ...spans[0].attributes, retrieval_score: Number.NaN } };
    assert.throws(() => exportTracesJsonl(spans, file), ValidationError);
    assert.equal(fs.existsSync(file), false);
  } finally {
    removeDir(directory);
  }
});

test('loading reports the line number of malformed JSON', () => {
  const text = jsonl(goodSpans()).split('\n');
  text[2] = '{"trace_id": ';
  assert.throws(() => parseTracesJsonl(text.join('\n')), /line 3: invalid JSON/);
});

test('loading rejects empty files and files without request spans', () => {
  assert.throws(() => parseTracesJsonl(''), /no spans/);
  assert.throws(() => parseTracesJsonl('\n\n'), /no spans/);
  const onlyChildren = goodSpans().filter((s) => s.name === GENERATE_SPAN).map((s) => ({ ...s, parent_span_id: null }));
  assert.throws(() => recordsFromSpans(parseTracesJsonl(jsonl(onlyChildren))), /no llm\.request spans/);
});

test('loading rejects duplicate span ids, orphan parents and bad shapes', () => {
  const spans = goodSpans();
  assert.throws(() => parseTracesJsonl(jsonl([spans[0], spans[0]])), /duplicate span id/);
  assert.throws(() => parseTracesJsonl(jsonl([spans[1]])), /parent .* not found/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], status: 'maybe' }])), /status/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], duration_ms: -1 }])), /duration_ms/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], start_ms: 'soon' }])), /start_ms/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], attributes: [] }])), /attributes/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], span_id: '' }])), /span_id/);
  assert.throws(() => parseTracesJsonl(jsonl([{ ...spans[0], parent_span_id: 5 }])), /parent_span_id/);
  assert.throws(() => parseTracesJsonl('[1, 2]\n'), /not an object/);
  assert.throws(() => parseTracesJsonl('NaN\n'), /invalid JSON/);
});

test('spans with the same span id in different traces are allowed', () => {
  const a = goodSpans();
  const b = a.map((s) => ({ ...s, trace_id: `${s.trace_id}-other` }));
  assert.equal(validateSpans([...a, ...b]).length, a.length * 2);
});

test('record validation rejects missing, negative, non-finite and mistyped fields', () => {
  const good = syntheticRecords(2, 1)[0];
  assert.deepEqual(validateRecord({ ...good, retrieval_score: undefined }).retrieval_score, null);
  assert.equal(validateRecord({ ...good, retrieval_score: null }).retrieval_score, null);
  assert.throws(() => validateRecord(null), ValidationError);
  assert.throws(() => validateRecord({ ...good, latency_ms: -1 }), ValidationError);
  assert.throws(() => validateRecord({ ...good, latency_ms: Number.NaN }), ValidationError);
  assert.throws(() => validateRecord({ ...good, input_tokens: '10' }), ValidationError);
  assert.throws(() => validateRecord({ ...good, abstained: 1 }), ValidationError);
  assert.throws(() => validateRecord({ ...good, retrieval_score: 'high' }), ValidationError);
  const { ts_ms: _omitted, ...withoutTimestamp } = good;
  assert.throws(() => validateRecord(withoutTimestamp), ValidationError);
});

test('recordsFromSpans orders records by start time and rejects spans missing scoring attributes', () => {
  const spans = goodSpans();
  const reversed = [...spans].reverse();
  const ordered = recordsFromSpans(reversed);
  assert.deepEqual(
    ordered.map((r) => r.ts_ms),
    [...ordered.map((r) => r.ts_ms)].sort((x, y) => x - y),
  );
  const stripped = spans.map((s) =>
    s.name === REQUEST_SPAN ? { ...s, attributes: { ...s.attributes, ungrounded: undefined } } : s,
  );
  assert.throws(() => recordsFromSpans(stripped), ValidationError);
});
