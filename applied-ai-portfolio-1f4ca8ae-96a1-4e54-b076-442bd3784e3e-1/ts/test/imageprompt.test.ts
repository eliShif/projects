import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import { compileBatch, compilePrompt, estimateTokens, validateSpec } from '../src/imageprompt';
import { ValidationError } from '../src/stats';

const FOX = {
  id: 'fox-1',
  subject: 'red fox',
  count: 2,
  colors: ['red', 'white'],
  style: 'photo',
  scene: 'on a foggy hill',
  forbidden: ['people'],
};

test('estimateTokens counts words and punctuation marks', () => {
  assert.equal(estimateTokens('a b, c'), 4);
  assert.equal(estimateTokens(''), 0);
  assert.equal(estimateTokens('Subject: red fox; Count: exactly 2; Colors: red; Style: photo'), 17);
});

test('validateSpec normalises a minimal spec and fills defaults', () => {
  const spec = validateSpec({ id: 's1', subject: '  red   fox ', count: 2, colors: ['Red'], style: 'photo' });
  assert.deepEqual(spec, {
    id: 's1',
    subject: 'red fox',
    count: 2,
    colors: ['red'],
    style: 'photo',
    scene: '',
    forbidden: [],
    aspect_ratio: '1:1',
  });
  assert.equal('text_in_image' in spec, false);
});

test('validateSpec rejects contract violations', () => {
  const base = { id: 's1', subject: 'mug', count: 1, colors: ['blue'], style: 'photo' };
  const bad: Array<[string, unknown]> = [
    ['non-object', 'text'],
    ['array', []],
    ['unknown key', { ...base, mood: 'happy' }],
    ['bad id', { ...base, id: 'has space' }],
    ['count zero', { ...base, count: 0 }],
    ['count too large', { ...base, count: 13 }],
    ['count fractional', { ...base, count: 1.5 }],
    ['count string', { ...base, count: '2' }],
    ['too many colors', { ...base, colors: ['a', 'b', 'c', 'd', 'e'] }],
    ['duplicate colors', { ...base, colors: ['blue', 'Blue'] }],
    ['color with digit', { ...base, colors: ['red1'] }],
    ['bad style', { ...base, style: 'oil_painting' }],
    ['quote in text', { ...base, text_in_image: 'He said "hi"' }],
    ['semicolon in scene', { ...base, scene: 'a; b' }],
    ['line break in subject', { ...base, subject: 'red\nfox' }],
    ['subject too long', { ...base, subject: 'x'.repeat(81) }],
    ['empty subject', { ...base, subject: '   ' }],
    ['forbidden equals subject', { ...base, forbidden: ['mug'] }],
    ['forbidden equals colour', { ...base, forbidden: ['blue'] }],
    ['too many forbidden', { ...base, forbidden: ['a1', 'b1', 'c1', 'd1', 'e1', 'f1', 'g1', 'h1', 'i1'] }],
    ['bad aspect ratio', { ...base, aspect_ratio: '2:1' }],
  ];
  for (const [label, raw] of bad) {
    assert.throws(() => validateSpec(raw), ValidationError, label);
  }
});

test('each template renders the expected prompt', () => {
  const spec = validateSpec(FOX);
  const v1 = compilePrompt(spec, 'v1_plain');
  assert.equal(v1.prompt, 'photo of 2 red fox, colors red, white, on a foggy hill');
  assert.equal(v1.negative_prompt, '');
  const v2 = compilePrompt(spec, 'v2_structured');
  assert.equal(v2.prompt, 'Subject: red fox; Count: exactly 2; Colors: red, white; Style: photo; Scene: on a foggy hill; Avoid: people');
  assert.deepEqual(v2.dropped, []);
  const v3 = compilePrompt(spec, 'v3_constraint_first');
  assert.equal(v3.prompt, 'exactly 2 red fox, colors: red, white, photo, on a foggy hill');
  assert.equal(v3.negative_prompt, 'people');
});

test('literal text is quoted in the structured templates and unquoted in the plain one', () => {
  const spec = validateSpec({ ...FOX, text_in_image: 'Fresh Bread' });
  assert.ok(compilePrompt(spec, 'v2_structured').prompt.includes('Text: "Fresh Bread" rendered exactly'));
  assert.ok(compilePrompt(spec, 'v3_constraint_first').prompt.includes('text "Fresh Bread" exactly'));
  assert.ok(compilePrompt(spec, 'v1_plain').prompt.includes('with the text Fresh Bread'));
});

test('the token budget drops optional parts in a recorded order', () => {
  const spec = validateSpec(FOX);
  const one = compilePrompt(spec, 'v2_structured', { maxTokens: 24 });
  assert.deepEqual(one.dropped, ['scene']);
  assert.equal(one.prompt, 'Subject: red fox; Count: exactly 2; Colors: red, white; Style: photo; Avoid: people');
  assert.equal(one.token_estimate, 23);
  const two = compilePrompt(spec, 'v2_structured', { maxTokens: 20 });
  assert.deepEqual(two.dropped, ['scene', 'avoid']);
  assert.equal(two.token_estimate, 19);
});

test('mandatory parts above the budget are refused instead of truncated', () => {
  const spec = validateSpec(FOX);
  assert.throws(() => compilePrompt(spec, 'v2_structured', { maxTokens: 8 }), ValidationError);
});

test('invalid compile options and versions are rejected', () => {
  const spec = validateSpec(FOX);
  assert.throws(() => compilePrompt(spec, 'v2_structured', { maxTokens: 7 }), ValidationError);
  assert.throws(() => compilePrompt(spec, 'v2_structured', { maxTokens: 75.5 }), ValidationError);
  assert.throws(() => compilePrompt(spec, 'v2_structured', { baseSeed: 1.5 }), ValidationError);
  assert.throws(() => compilePrompt(spec, 'v9_unknown' as never), ValidationError);
});

test('compilation is deterministic and seeds depend on spec, version and base seed', () => {
  const spec = validateSpec(FOX);
  const a = compilePrompt(spec, 'v2_structured');
  const b = compilePrompt(spec, 'v2_structured');
  assert.deepEqual(a, b);
  assert.match(a.prompt_sha256, /^[0-9a-f]{64}$/);
  assert.ok(Number.isInteger(a.seed) && a.seed >= 0 && a.seed < 2 ** 32);
  assert.notEqual(compilePrompt(spec, 'v2_structured', { baseSeed: 1 }).seed, a.seed);
  assert.notEqual(compilePrompt(spec, 'v1_plain').seed, a.seed);
  assert.notEqual(compilePrompt(validateSpec({ ...FOX, id: 'fox-2' }), 'v2_structured').seed, a.seed);
});

test('compileBatch validates every spec and reports a stable digest', () => {
  const short = { id: 's2', subject: 'mug', count: 1, colors: [], style: 'photo' };
  const batch = compileBatch([FOX, short], 'v2_structured', { maxTokens: 24 });
  assert.equal(batch.prompts.length, 2);
  assert.equal(batch.specs_with_dropped_parts, 1);
  assert.equal(compileBatch([FOX, short], 'v2_structured', { maxTokens: 24 }).digest, batch.digest);
  const changed = compileBatch([{ ...FOX, count: 3 }, short], 'v2_structured', { maxTokens: 24 });
  assert.notEqual(changed.digest, batch.digest);
});

test('compileBatch rejects empty batches, duplicate ids and invalid specs with their position', () => {
  assert.throws(() => compileBatch([], 'v1_plain'), ValidationError);
  assert.throws(() => compileBatch([FOX, { ...FOX }], 'v1_plain'), /duplicate spec id 'fox-1'/);
  assert.throws(() => compileBatch([FOX, { ...FOX, id: 'fox-2', count: 0 }], 'v1_plain'), /spec #2/);
});
