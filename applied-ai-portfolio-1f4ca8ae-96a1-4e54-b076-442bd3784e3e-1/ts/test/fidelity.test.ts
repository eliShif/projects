import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import {
  compareFidelityPaired,
  FidelityResult,
  ImageAnnotation,
  scoreAll,
  scoreAnnotation,
  summarizeFidelity,
  validateAnnotation,
} from '../src/fidelity';
import { validateSpec } from '../src/imageprompt';
import { ValidationError } from '../src/stats';

const SPEC = validateSpec({
  id: 'a',
  subject: 'red fox',
  count: 2,
  colors: ['red', 'white'],
  style: 'photo',
  text_in_image: 'OPEN',
  forbidden: ['people', 'logo'],
});

const PERFECT = {
  spec_id: 'a',
  variant: 'v1',
  subject_present: true,
  subject_count: 2,
  colors: ['red', 'white', 'green'],
  style: 'photo',
  text: 'OPEN',
  elements: ['background'],
};

function annotation(overrides: Record<string, unknown> = {}): ImageAnnotation {
  return validateAnnotation({ ...PERFECT, ...overrides });
}

test('validateAnnotation normalises case and whitespace', () => {
  const a = annotation({ colors: [' Red '], style: 'Photo', text: '  OPEN  ' });
  assert.deepEqual(a.colors, ['red']);
  assert.equal(a.style, 'photo');
  assert.equal(a.text, 'OPEN');
});

test('validateAnnotation rejects malformed annotations', () => {
  const bad: Array<[string, unknown]> = [
    ['non-object', 3],
    ['unknown key', { ...PERFECT, caption: 'x' }],
    ['bad spec id', { ...PERFECT, spec_id: 'a b' }],
    ['bad variant', { ...PERFECT, variant: '' }],
    ['present not boolean', { ...PERFECT, subject_present: 'yes' }],
    ['negative count', { ...PERFECT, subject_count: -1 }],
    ['fractional count', { ...PERFECT, subject_count: 1.5 }],
    ['present with zero count', { ...PERFECT, subject_present: true, subject_count: 0 }],
    ['absent with nonzero count', { ...PERFECT, subject_present: false, subject_count: 2 }],
    ['empty style', { ...PERFECT, style: ' ' }],
    ['numeric text', { ...PERFECT, text: 5 }],
    ['overlong text', { ...PERFECT, text: 'x'.repeat(201) }],
    ['colors not array', { ...PERFECT, colors: 'red' }],
    ['empty colour entry', { ...PERFECT, colors: [''] }],
  ];
  for (const [label, raw] of bad) {
    assert.throws(() => validateAnnotation(raw), ValidationError, label);
  }
});

test('a faithful annotation passes every check', () => {
  const result = scoreAnnotation(SPEC, annotation());
  assert.equal(result.passed_all, true);
  assert.equal(result.applicable, 6);
  assert.equal(result.score, 1);
  assert.deepEqual(result.failures, []);
});

test('each violated check is reported on its own', () => {
  const cases: Array<[string, Record<string, unknown>, string[]]> = [
    ['wrong count', { subject_count: 3 }, ['count']],
    ['missing colour', { colors: ['red'] }, ['colors']],
    ['wrong style', { style: 'watercolor' }, ['style']],
    ['truncated text', { text: 'OPE' }, ['text']],
    ['text case differs', { text: 'open' }, ['text']],
    ['no text', { text: null }, ['text']],
    ['forbidden element', { elements: ['background', 'logo'] }, ['forbidden']],
  ];
  for (const [label, overrides, expected] of cases) {
    const result = scoreAnnotation(SPEC, annotation(overrides));
    assert.deepEqual(result.failures, expected, label);
    assert.equal(result.passed_all, false, label);
    assert.equal(result.passed, 5, label);
  }
});

test('a missing subject fails the subject and count checks', () => {
  const result = scoreAnnotation(SPEC, annotation({ subject_present: false, subject_count: 0, colors: [], text: null, elements: [] }));
  assert.ok(result.failures.includes('subject'));
  assert.ok(result.failures.includes('count'));
  assert.equal(result.passed_all, false);
});

test('checks that the spec does not request are not applicable', () => {
  const plain = validateSpec({ id: 'a', subject: 'mug', count: 1, colors: ['red'], style: 'photo' });
  const result = scoreAnnotation(plain, annotation({ subject_count: 1 }));
  assert.equal(result.checks.text, null);
  assert.equal(result.checks.forbidden, null);
  assert.equal(result.applicable, 4);
  const bare = validateSpec({ id: 'a', subject: 'mug', count: 1, colors: [], style: 'photo' });
  assert.equal(scoreAnnotation(bare, annotation({ subject_count: 1 })).applicable, 3);
});

test('scoreAnnotation refuses an annotation that belongs to another spec', () => {
  assert.throws(() => scoreAnnotation(SPEC, annotation({ spec_id: 'b' })), ValidationError);
});

test('scoreAll joins by spec id and rejects unknown, repeated and empty input', () => {
  assert.equal(scoreAll([SPEC], [annotation(), annotation({ variant: 'v2' })]).length, 2);
  assert.throws(() => scoreAll([SPEC], [annotation({ spec_id: 'zzz' })]), /unknown spec/);
  assert.throws(() => scoreAll([SPEC], [annotation(), annotation()]), /duplicate annotation/);
  assert.throws(() => scoreAll([SPEC, SPEC], [annotation()]), /duplicate spec id/);
  assert.throws(() => scoreAll([SPEC], []), ValidationError);
});

test('summarizeFidelity reports per-variant and per-check rates', () => {
  const ids = ['a', 'b', 'c', 'd'];
  const specs = ids.map((id) => validateSpec({ id, subject: 'mug', count: 2, colors: ['red'], style: 'photo' }));
  const make = (id: string, variant: string, ok: boolean): ImageAnnotation =>
    annotation({ spec_id: id, variant, subject_count: ok ? 2 : 3, text: null, elements: [] });
  const annotations = [
    ...ids.map((id, i) => make(id, 'v1', i < 2)),
    ...ids.map((id) => make(id, 'v2', true)),
  ];
  const [v1, v2] = summarizeFidelity(scoreAll(specs, annotations));
  assert.equal(v1.variant, 'v1');
  assert.equal(v1.n, 4);
  assert.equal(v1.pass_all_rate, 0.5);
  assert.ok(v1.pass_all_ci[0] < 0.5 && v1.pass_all_ci[1] > 0.5);
  assert.deepEqual(v1.per_check.count, { applicable: 4, pass_rate: 0.5 });
  assert.deepEqual(v1.per_check.text, { applicable: 0, pass_rate: null });
  assert.equal(v1.failure_counts.count, 2);
  assert.equal(v1.mean_score, 0.875);
  assert.equal(v2.pass_all_rate, 1);
  assert.ok(v2.pass_all_ci[1] > 0.99);
  assert.throws(() => summarizeFidelity([]), ValidationError);
});

function outcome(specId: string, variant: string, passed: boolean): FidelityResult {
  return {
    spec_id: specId,
    variant,
    checks: { subject: true, count: passed, colors: null, style: true, text: null, forbidden: null },
    applicable: 3,
    passed: passed ? 3 : 2,
    score: passed ? 1 : 2 / 3,
    passed_all: passed,
    failures: passed ? [] : ['count'],
  };
}

function pairedData(n: number, controlPasses: number, treatmentPasses: number): FidelityResult[] {
  const out: FidelityResult[] = [];
  for (let i = 0; i < n; i += 1) {
    out.push(outcome(`s${i}`, 'ctl', i < controlPasses));
    out.push(outcome(`s${i}`, 'trt', i < treatmentPasses));
  }
  return out;
}

test('paired comparison ships a clear improvement and keeps control for a clear regression', () => {
  const better = compareFidelityPaired(pairedData(40, 20, 40), { control: 'ctl', treatment: 'trt', seed: 3 });
  assert.equal(better.verdict, 'ship_treatment');
  assert.equal(better.specs_compared, 40);
  assert.equal(better.control_pass_rate, 0.5);
  assert.equal(better.treatment_pass_rate, 1);
  assert.equal(better.treatment_only_pass, 20);
  assert.equal(better.control_only_pass, 0);
  assert.ok(better.ci_lower > 0 && Math.abs(better.estimate - 0.5) < 1e-12);
  const worse = compareFidelityPaired(pairedData(40, 20, 40), { control: 'trt', treatment: 'ctl', seed: 3 });
  assert.equal(worse.verdict, 'keep_control');
  assert.ok(worse.ci_upper < 0);
});

test('paired comparison is reproducible for a seed and inconclusive for equal outcomes', () => {
  const data = pairedData(40, 20, 25);
  const a = compareFidelityPaired(data, { control: 'ctl', treatment: 'trt', seed: 5 });
  const b = compareFidelityPaired(data, { control: 'ctl', treatment: 'trt', seed: 5 });
  assert.deepEqual(a, b);
  const same = compareFidelityPaired(pairedData(40, 20, 20), { control: 'ctl', treatment: 'trt', seed: 5 });
  assert.equal(same.verdict, 'inconclusive');
  assert.equal(same.estimate, 0);
});

test('paired comparison refuses to decide on too few specs', () => {
  const result = compareFidelityPaired(pairedData(10, 0, 10), { control: 'ctl', treatment: 'trt' });
  assert.equal(result.verdict, 'insufficient_data');
  assert.equal(result.specs_compared, 10);
});

test('paired comparison counts unmatched specs and rejects unusable input', () => {
  const data = [...pairedData(40, 20, 40), outcome('only-control-1', 'ctl', true), outcome('only-control-2', 'ctl', false)];
  assert.equal(compareFidelityPaired(data, { control: 'ctl', treatment: 'trt' }).specs_unmatched, 2);
  assert.throws(() => compareFidelityPaired(pairedData(5, 1, 2), { control: 'ctl', treatment: 'missing' }), ValidationError);
  assert.throws(() => compareFidelityPaired(pairedData(5, 1, 2), { control: 'ctl', treatment: 'ctl' }), ValidationError);
  assert.throws(() => compareFidelityPaired(pairedData(5, 1, 2), { control: 'ctl', treatment: 'trt', minSpecs: 1 }), ValidationError);
  const disjoint = [outcome('x', 'ctl', true), outcome('y', 'trt', true)];
  assert.throws(() => compareFidelityPaired(disjoint, { control: 'ctl', treatment: 'trt' }), ValidationError);
});
