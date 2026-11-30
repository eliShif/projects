import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import {
  analyzeFeedback,
  assignVariant,
  clusterRateDifferenceCi,
  decide,
  pairedBootstrapCi,
  sampleRatioMismatch,
} from '../src/abtest';
import { FeedbackEvent } from '../src/feedback';
import { ValidationError } from '../src/stats';

function arm(variant: string, users: number, ups: (index: number) => number, perUser = 4): FeedbackEvent[] {
  const out: FeedbackEvent[] = [];
  for (let i = 0; i < users; i += 1) {
    for (let j = 0; j < perUser; j += 1) {
      out.push({
        event_id: `${variant}-${i}-${j}`,
        user_id: `${variant}-u${i}`,
        spec_id: `s${j}`,
        variant,
        rating: j < ups(i) ? 'up' : 'down',
        ts_ms: 1 + j,
      });
    }
  }
  return out;
}

const lowPattern = (i: number): number => (i % 2 === 0 ? 1 : 3);
const highPattern = (i: number): number => (i % 2 === 0 ? 2 : 4);

test('assignVariant is stable, roughly balanced and depends on the experiment id', () => {
  const variants = ['A', 'B'];
  let a = 0;
  let differs = 0;
  for (let i = 0; i < 200; i += 1) {
    const first = assignVariant(`user-${i}`, 'exp-1', variants);
    assert.equal(assignVariant(`user-${i}`, 'exp-1', variants), first);
    a += first === 'A' ? 1 : 0;
    differs += assignVariant(`user-${i}`, 'exp-2', variants) !== first ? 1 : 0;
  }
  assert.ok(a > 70 && a < 130, `unbalanced assignment: ${a} of 200 in A`);
  assert.ok(differs > 0, 'assignment should change with the experiment id');
});

test('assignVariant rejects invalid arguments', () => {
  assert.throws(() => assignVariant('', 'exp', ['A', 'B']), ValidationError);
  assert.throws(() => assignVariant('u', '', ['A', 'B']), ValidationError);
  assert.throws(() => assignVariant('u', 'exp', ['A']), ValidationError);
  assert.throws(() => assignVariant('u', 'exp', ['A', 'A']), ValidationError);
  assert.throws(() => assignVariant('u', 'exp', ['A', '']), ValidationError);
});

test('sampleRatioMismatch flags only large imbalances', () => {
  assert.deepEqual(sampleRatioMismatch(500, 500), { chi_square: 0, mismatch: false });
  assert.equal(sampleRatioMismatch(520, 480).mismatch, false);
  assert.equal(sampleRatioMismatch(100, 300).chi_square, 100);
  assert.equal(sampleRatioMismatch(100, 300).mismatch, true);
  assert.equal(sampleRatioMismatch(600, 400).chi_square, 40);
  assert.throws(() => sampleRatioMismatch(0, 0), ValidationError);
  assert.throws(() => sampleRatioMismatch(-1, 5), ValidationError);
  assert.throws(() => sampleRatioMismatch(1.5, 5), ValidationError);
});

test('decide follows the interval and the minimum effect', () => {
  assert.equal(decide(0.01, 0.2), 'ship_treatment');
  assert.equal(decide(-0.1, 0.1), 'inconclusive');
  assert.equal(decide(-0.2, -0.01), 'keep_control');
  assert.equal(decide(0.02, 0.2, 0.05), 'inconclusive');
  assert.equal(decide(0, 0), 'inconclusive');
  assert.throws(() => decide(0.2, 0.1), ValidationError);
  assert.throws(() => decide(Number.NaN, 0.1), ValidationError);
  assert.throws(() => decide(0, 0.1, -0.1), ValidationError);
});

test('pairedBootstrapCi is exact for constant input, reproducible and narrower for larger samples', () => {
  assert.deepEqual(pairedBootstrapCi([0, 0, 0, 0]), { estimate: 0, lower: 0, upper: 0 });
  const small = [0, 1, 0, 1, 1, 0, 1, 1, 1, 0];
  const first = pairedBootstrapCi(small, { seed: 4 });
  assert.deepEqual(pairedBootstrapCi(small, { seed: 4 }), first);
  assert.ok(Math.abs(first.estimate - 0.6) < 1e-12);
  assert.ok(first.lower <= first.estimate && first.estimate <= first.upper);
  const large = Array.from({ length: 10 }, () => small).flat();
  const wide = first.upper - first.lower;
  const narrow = pairedBootstrapCi(large, { seed: 4 });
  assert.ok(narrow.upper - narrow.lower < wide);
});

test('pairedBootstrapCi rejects invalid input and options', () => {
  assert.throws(() => pairedBootstrapCi([]), ValidationError);
  assert.throws(() => pairedBootstrapCi([1, Number.NaN]), ValidationError);
  assert.throws(() => pairedBootstrapCi([1, 2], { iterations: 100 }), ValidationError);
  assert.throws(() => pairedBootstrapCi([1, 2], { level: 1 }), ValidationError);
  assert.throws(() => pairedBootstrapCi([1, 2], { seed: 1.5 }), ValidationError);
});

test('clusterRateDifferenceCi is exact for identical clusters and validates clusters', () => {
  const control = Array.from({ length: 60 }, () => ({ successes: 1, total: 2 }));
  const treatment = Array.from({ length: 60 }, () => ({ successes: 2, total: 2 }));
  const result = clusterRateDifferenceCi(control, treatment);
  assert.equal(result.control_rate, 0.5);
  assert.equal(result.treatment_rate, 1);
  assert.deepEqual([result.estimate, result.lower, result.upper], [0.5, 0.5, 0.5]);
  assert.throws(() => clusterRateDifferenceCi([], treatment), ValidationError);
  assert.throws(() => clusterRateDifferenceCi(control, [{ successes: 1, total: 0 }]), ValidationError);
  assert.throws(() => clusterRateDifferenceCi(control, [{ successes: 3, total: 2 }]), ValidationError);
  assert.throws(() => clusterRateDifferenceCi(control, [{ successes: 0.5, total: 2 }]), ValidationError);
});

test('analyzeFeedback ships a clear improvement and keeps control for a clear regression', () => {
  const events = [...arm('A', 100, lowPattern), ...arm('B', 100, highPattern)];
  const win = analyzeFeedback(events, { control: 'A', treatment: 'B', seed: 9 });
  assert.equal(win.verdict, 'ship_treatment');
  assert.equal(win.control_rate, 0.5);
  assert.equal(win.treatment_rate, 0.75);
  assert.equal(win.estimate, 0.25);
  assert.ok(win.ci_lower > 0 && win.ci_lower < 0.25 && win.ci_upper > 0.25);
  assert.equal(win.users_control, 100);
  assert.equal(win.events_treatment, 400);
  assert.equal(win.srm_mismatch, false);
  const loss = analyzeFeedback(events, { control: 'B', treatment: 'A', seed: 9 });
  assert.equal(loss.verdict, 'keep_control');
});

test('analyzeFeedback is inconclusive without a difference and honours a minimum effect', () => {
  const same = [...arm('A', 100, lowPattern), ...arm('B', 100, lowPattern)];
  const none = analyzeFeedback(same, { control: 'A', treatment: 'B', seed: 9 });
  assert.equal(none.estimate, 0);
  assert.equal(none.verdict, 'inconclusive');
  const events = [...arm('A', 100, lowPattern), ...arm('B', 100, highPattern)];
  const strict = analyzeFeedback(events, { control: 'A', treatment: 'B', seed: 9, minEffect: 0.5 });
  assert.equal(strict.verdict, 'inconclusive');
});

test('analyzeFeedback is reproducible for a seed', () => {
  const events = [...arm('A', 50, lowPattern), ...arm('B', 50, highPattern)];
  assert.deepEqual(
    analyzeFeedback(events, { control: 'A', treatment: 'B', seed: 2 }),
    analyzeFeedback(events, { control: 'A', treatment: 'B', seed: 2 }),
  );
});

test('an assignment imbalance or a small sample blocks the verdict', () => {
  const skewed = [...arm('A', 100, lowPattern), ...arm('B', 300, highPattern)];
  const blocked = analyzeFeedback(skewed, { control: 'A', treatment: 'B' });
  assert.equal(blocked.verdict, 'invalid_assignment');
  assert.equal(blocked.srm_mismatch, true);
  const small = [...arm('A', 10, lowPattern), ...arm('B', 10, highPattern)];
  assert.equal(analyzeFeedback(small, { control: 'A', treatment: 'B' }).verdict, 'insufficient_data');
  assert.notEqual(analyzeFeedback(small, { control: 'A', treatment: 'B', minUsersPerArm: 5 }).verdict, 'insufficient_data');
});

test('events of other variants are ignored and counted', () => {
  const events = [...arm('A', 40, lowPattern), ...arm('B', 40, highPattern), ...arm('C', 3, lowPattern)];
  const result = analyzeFeedback(events, { control: 'A', treatment: 'B' });
  assert.equal(result.ignored_events, 12);
});

test('analyzeFeedback rejects unusable input and options', () => {
  const a = arm('A', 40, lowPattern);
  const b = arm('B', 40, highPattern);
  assert.throws(() => analyzeFeedback(a, { control: 'A', treatment: 'B' }), /both variants/);
  assert.throws(() => analyzeFeedback([...a, ...b], { control: 'A', treatment: 'A' }), ValidationError);
  assert.throws(() => analyzeFeedback([...a, ...b], { control: '', treatment: 'B' }), ValidationError);
  assert.throws(() => analyzeFeedback([...a, ...b], { control: 'A', treatment: 'B', minUsersPerArm: 0 }), ValidationError);
  assert.throws(() => analyzeFeedback([...a, ...b], { control: 'A', treatment: 'B', minEffect: 1 }), ValidationError);
  assert.throws(() => analyzeFeedback([...a, ...b], { control: 'A', treatment: 'B', iterations: 10 }), ValidationError);
});
