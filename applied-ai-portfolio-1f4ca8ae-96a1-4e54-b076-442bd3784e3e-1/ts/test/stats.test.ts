import { test } from 'node:test';
import * as assert from 'node:assert/strict';

import { ksCritical, ksStatistic, latencyStats, median, nextUp, percentile, psi, ValidationError, wilson } from '../src/stats';

function close(actual: number, expected: number, tolerance = 1e-9): void {
  assert.ok(Math.abs(actual - expected) <= tolerance, `expected ${actual} to be within ${tolerance} of ${expected}`);
}

test('percentile follows the linear-interpolation definition', () => {
  close(percentile([1, 2, 3, 4], 50), 2.5);
  close(percentile([10], 99), 10);
  const hundredOne = Array.from({ length: 101 }, (_, i) => i);
  close(percentile(hundredOne, 99), 99);
  close(percentile(hundredOne, 95), 95);
  close(percentile([5, 1, 3], 0), 1);
  close(percentile([5, 1, 3], 100), 5);
});

test('percentile and median do not reorder or mutate the input', () => {
  const values = [3, 1, 2];
  percentile(values, 50);
  median(values);
  assert.deepEqual(values, [3, 1, 2]);
});

test('percentile rejects invalid input', () => {
  assert.throws(() => percentile([], 50), ValidationError);
  assert.throws(() => percentile([1, Number.NaN], 50), ValidationError);
  assert.throws(() => percentile([1, -1], 50), ValidationError);
  assert.throws(() => percentile([1, Infinity], 50), ValidationError);
  assert.throws(() => percentile([1, 2], 101), ValidationError);
  assert.throws(() => percentile([1, 2], -1), ValidationError);
  assert.throws(() => percentile([1, 2], Number.NaN), ValidationError);
});

test('latencyStats reports p50, p95 and p99 with the sample count', () => {
  const stats = latencyStats(Array.from({ length: 101 }, (_, i) => i));
  assert.equal(stats.count, 101);
  close(stats.p50_ms, 50);
  close(stats.p95_ms, 95);
  close(stats.p99_ms, 99);
  assert.throws(() => latencyStats([]), ValidationError);
});

test('wilson interval matches a known value and validates its arguments', () => {
  const [low, high] = wilson(5, 10);
  close(low, 0.2366, 1e-3);
  close(high, 0.7634, 1e-3);
  close(low + high, 1, 1e-12);
  const [zeroLow, zeroHigh] = wilson(0, 200);
  close(zeroLow, 0, 1e-12);
  assert.ok(zeroHigh > 0 && zeroHigh < 0.03);
  assert.throws(() => wilson(1, 0), ValidationError);
  assert.throws(() => wilson(-1, 5), ValidationError);
  assert.throws(() => wilson(6, 5), ValidationError);
});

test('psi is zero for identical samples and matches a hand-computed value', () => {
  const reference = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
  close(psi(reference, reference, 2), 0);
  // reference quantile edge at 5.5; current shares are [0.9, 0.1] against [0.5, 0.5]
  const current = [1, 1, 1, 1, 1, 1, 1, 1, 1, 10];
  close(psi(reference, current, 2), 0.4 * Math.log(1.8) + 0.4 * Math.log(5), 1e-12);
});

test('psi separates a shifted sample from an unshifted one', () => {
  const reference = Array.from({ length: 200 }, (_, i) => i);
  const same = Array.from({ length: 100 }, (_, i) => i * 2);
  const shifted = Array.from({ length: 100 }, (_, i) => 150 + i);
  assert.ok(psi(reference, same) < 0.05);
  assert.ok(psi(reference, shifted) > 0.25);
});

test('psi handles a constant reference without dividing by zero', () => {
  close(psi([5, 5, 5, 5], [5, 5, 5], 5), 0);
  assert.ok(psi([5, 5, 5, 5], [9, 9, 9], 5) > 0.25);
  assert.ok(psi([5, 5, 5, 5], [1, 1, 1], 5) > 0.25);
});

test('psi rejects invalid input', () => {
  assert.throws(() => psi([], [1]), ValidationError);
  assert.throws(() => psi([1], []), ValidationError);
  assert.throws(() => psi([1, 2, 3], [Number.NaN]), ValidationError);
  assert.throws(() => psi([1, 2, 3], [1, 2], 1), ValidationError);
  assert.throws(() => psi([1, 2, 3], [1, 2], 2.5), ValidationError);
});

test('nextUp returns the adjacent larger double', () => {
  assert.ok(nextUp(1) > 1);
  assert.equal(nextUp(1), 1 + Number.EPSILON);
  assert.equal(nextUp(0), Number.MIN_VALUE);
  assert.ok(nextUp(-1) > -1 && nextUp(-1) < -1 + 2 * Number.EPSILON);
  assert.equal(nextUp(Infinity), Infinity);
});

test('ksStatistic matches hand-computed distances', () => {
  close(ksStatistic([1, 2, 3], [2, 3, 4]), 1 / 3);
  close(ksStatistic([1, 2, 3], [1, 2, 3]), 0);
  close(ksStatistic([1, 2, 3], [10, 11, 12]), 1);
  close(ksStatistic([1, 2, 3], [1.5, 2.5]), ksStatistic([1.5, 2.5], [1, 2, 3]));
});

test('ksStatistic and ksCritical reject invalid input', () => {
  assert.throws(() => ksStatistic([], [1]), ValidationError);
  assert.throws(() => ksStatistic([1], [Number.NaN]), ValidationError);
  assert.throws(() => ksCritical(0, 5, 0.01), ValidationError);
  assert.throws(() => ksCritical(5, 5, 0), ValidationError);
  assert.throws(() => ksCritical(5, 5, 1), ValidationError);
});

test('ksCritical shrinks as the samples grow and as alpha grows', () => {
  assert.ok(ksCritical(600, 200, 1e-4) < ksCritical(60, 20, 1e-4));
  assert.ok(ksCritical(600, 200, 1e-2) < ksCritical(600, 200, 1e-4));
  // 1.358 is the textbook 5% coefficient: c(alpha) * sqrt((n + m) / (n m)) with n = m = 100
  close(ksCritical(100, 100, 0.05), 1.3581 * Math.sqrt(2 / 100), 1e-3);
});
