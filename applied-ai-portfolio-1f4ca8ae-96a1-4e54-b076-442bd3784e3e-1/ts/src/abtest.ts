/**
 * Offline A/B analysis for prompt variants.
 *
 * - `assignVariant`: stable hash-based assignment of a user to a variant within an experiment.
 * - `sampleRatioMismatch`: chi-square check of a 50/50 assignment; a mismatch means the comparison is not trusted.
 * - `pairedBootstrapCi`: bootstrap interval for the mean of per-item differences (items seen under both variants).
 * - `clusterRateDifferenceCi`: bootstrap interval for the difference of two rates when each user is a cluster of events.
 * - `analyzeFeedback`: cleaned feedback events -> verdict (ship_treatment, keep_control, inconclusive,
 *   insufficient_data, invalid_assignment).
 *
 * All inputs are recorded or synthetic files. No traffic is routed, so this is the analysis half of an experiment,
 * not a live experimentation platform.
 */
import { createHash } from 'node:crypto';

import { FeedbackEvent } from './feedback';
import { makeRng } from './rng';
import { isNum, ValidationError } from './stats';

export const AB_SCOPE =
  'offline analysis of recorded or synthetic files; no live traffic is routed, no image model is invoked, thresholds are uncalibrated defaults';

export type Verdict = 'ship_treatment' | 'keep_control' | 'inconclusive' | 'insufficient_data' | 'invalid_assignment';

export interface BootstrapOptions {
  iterations?: number;
  seed?: number;
  level?: number;
}

export interface Interval {
  estimate: number;
  lower: number;
  upper: number;
}

export interface Cluster {
  successes: number;
  total: number;
}

/** Chi-square critical value for one degree of freedom at p = 0.001. */
export const SRM_CRITICAL = 10.828;

function bootstrapSettings(options: BootstrapOptions): { iterations: number; seed: number; level: number } {
  const iterations = options.iterations ?? 2000;
  const seed = options.seed ?? 17;
  const level = options.level ?? 0.95;
  if (!Number.isInteger(iterations) || iterations < 200 || iterations > 100000) {
    throw new ValidationError('iterations must be an integer within [200, 100000]');
  }
  if (!Number.isInteger(seed)) {
    throw new ValidationError('seed must be an integer');
  }
  if (!isNum(level) || level <= 0 || level >= 1) {
    throw new ValidationError('level must be within (0, 1)');
  }
  return { iterations, seed, level };
}

function quantileSorted(sorted: readonly number[], q: number): number {
  const point = q * (sorted.length - 1);
  const lo = Math.floor(point);
  const hi = Math.ceil(point);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (point - lo);
}

function intervalFrom(draws: number[], estimate: number, level: number): Interval {
  draws.sort((a, b) => a - b);
  const alpha = (1 - level) / 2;
  return { estimate, lower: quantileSorted(draws, alpha), upper: quantileSorted(draws, 1 - alpha) };
}

/** Percentile bootstrap for the mean of paired differences (one value per item). */
export function pairedBootstrapCi(values: readonly number[], options: BootstrapOptions = {}): Interval {
  const { iterations, seed, level } = bootstrapSettings(options);
  if (values.length === 0 || values.some((v) => !isNum(v))) {
    throw new ValidationError('values must be a nonempty array of finite numbers');
  }
  const n = values.length;
  const rng = makeRng(seed, 'paired-bootstrap');
  const draws: number[] = [];
  for (let it = 0; it < iterations; it += 1) {
    let sum = 0;
    for (let i = 0; i < n; i += 1) {
      sum += values[Math.floor(rng() * n)];
    }
    draws.push(sum / n);
  }
  const estimate = values.reduce((a, b) => a + b, 0) / n;
  return intervalFrom(draws, estimate, level);
}

function checkClusters(clusters: readonly Cluster[], name: string): void {
  if (clusters.length === 0) {
    throw new ValidationError(`${name} must contain at least one cluster`);
  }
  for (const c of clusters) {
    if (!Number.isInteger(c.total) || c.total < 1 || !Number.isInteger(c.successes) || c.successes < 0 || c.successes > c.total) {
      throw new ValidationError(`${name} has an invalid cluster (need integer 0 <= successes <= total, total >= 1)`);
    }
  }
}

function pooledRate(clusters: readonly Cluster[]): number {
  let s = 0;
  let t = 0;
  for (const c of clusters) {
    s += c.successes;
    t += c.total;
  }
  return s / t;
}

export interface RateDifference extends Interval {
  control_rate: number;
  treatment_rate: number;
}

/** Percentile bootstrap (resampling users within each arm) for treatment rate minus control rate. */
export function clusterRateDifferenceCi(
  control: readonly Cluster[],
  treatment: readonly Cluster[],
  options: BootstrapOptions = {},
): RateDifference {
  const { iterations, seed, level } = bootstrapSettings(options);
  checkClusters(control, 'control');
  checkClusters(treatment, 'treatment');
  const rng = makeRng(seed, 'cluster-bootstrap');
  const resampled = (clusters: readonly Cluster[]): number => {
    let s = 0;
    let t = 0;
    for (let i = 0; i < clusters.length; i += 1) {
      const c = clusters[Math.floor(rng() * clusters.length)];
      s += c.successes;
      t += c.total;
    }
    return s / t;
  };
  const draws: number[] = [];
  for (let it = 0; it < iterations; it += 1) {
    const a = resampled(control);
    const b = resampled(treatment);
    draws.push(b - a);
  }
  const controlRate = pooledRate(control);
  const treatmentRate = pooledRate(treatment);
  return { ...intervalFrom(draws, treatmentRate - controlRate, level), control_rate: controlRate, treatment_rate: treatmentRate };
}

/** Decision rule on a confidence interval for (treatment - control). */
export function decide(lower: number, upper: number, minEffect = 0): 'ship_treatment' | 'keep_control' | 'inconclusive' {
  if (!isNum(lower) || !isNum(upper) || lower > upper || !isNum(minEffect) || minEffect < 0) {
    throw new ValidationError('need finite lower <= upper and minEffect >= 0');
  }
  if (lower > minEffect) {
    return 'ship_treatment';
  }
  if (upper < 0) {
    return 'keep_control';
  }
  return 'inconclusive';
}

export function assignVariant(userId: string, experimentId: string, variants: readonly string[]): string {
  if (typeof userId !== 'string' || userId === '' || typeof experimentId !== 'string' || experimentId === '') {
    throw new ValidationError('userId and experimentId must be non-empty strings');
  }
  if (variants.length < 2 || new Set(variants).size !== variants.length || variants.some((v) => typeof v !== 'string' || v === '')) {
    throw new ValidationError('variants must list at least two distinct non-empty names');
  }
  const word = createHash('sha256').update(`${experimentId}|${userId}`).digest().readUInt32BE(0);
  return variants[word % variants.length];
}

export function sampleRatioMismatch(nControl: number, nTreatment: number): { chi_square: number; mismatch: boolean } {
  if (!Number.isInteger(nControl) || !Number.isInteger(nTreatment) || nControl < 0 || nTreatment < 0 || nControl + nTreatment === 0) {
    throw new ValidationError('arm sizes must be non-negative integers with a positive total');
  }
  const expected = (nControl + nTreatment) / 2;
  const chi = ((nControl - expected) ** 2 + (nTreatment - expected) ** 2) / expected;
  return { chi_square: chi, mismatch: chi > SRM_CRITICAL };
}

export interface AbOptions extends BootstrapOptions {
  control: string;
  treatment: string;
  minUsersPerArm?: number;
  minEffect?: number;
}

export interface AbResult {
  control: string;
  treatment: string;
  users_control: number;
  users_treatment: number;
  events_control: number;
  events_treatment: number;
  ignored_events: number;
  control_rate: number;
  treatment_rate: number;
  estimate: number;
  ci_lower: number;
  ci_upper: number;
  level: number;
  iterations: number;
  seed: number;
  srm_chi_square: number;
  srm_mismatch: boolean;
  min_users_per_arm: number;
  min_effect: number;
  verdict: Verdict;
  scope: string;
}

/** Analyses cleaned feedback events (rating 'up' counts as success; the user is the resampling unit). */
export function analyzeFeedback(events: readonly FeedbackEvent[], options: AbOptions): AbResult {
  const { control, treatment } = options;
  if (typeof control !== 'string' || typeof treatment !== 'string' || control === '' || treatment === '' || control === treatment) {
    throw new ValidationError('control and treatment must be two different non-empty variant names');
  }
  const minUsers = options.minUsersPerArm ?? 30;
  const minEffect = options.minEffect ?? 0;
  if (!Number.isInteger(minUsers) || minUsers < 1) {
    throw new ValidationError('minUsersPerArm must be a positive integer');
  }
  if (!isNum(minEffect) || minEffect < 0 || minEffect >= 1) {
    throw new ValidationError('minEffect must be within [0, 1)');
  }
  const settings = bootstrapSettings(options);
  const perUser = new Map<string, Cluster & { variant: string }>();
  let ignored = 0;
  for (const event of events) {
    if (event.variant !== control && event.variant !== treatment) {
      ignored += 1;
      continue;
    }
    const key = `${event.variant}\u0000${event.user_id}`;
    const cluster = perUser.get(key) ?? { variant: event.variant, successes: 0, total: 0 };
    cluster.total += 1;
    cluster.successes += event.rating === 'up' ? 1 : 0;
    perUser.set(key, cluster);
  }
  const controlClusters = [...perUser.values()].filter((c) => c.variant === control);
  const treatmentClusters = [...perUser.values()].filter((c) => c.variant === treatment);
  if (controlClusters.length === 0 || treatmentClusters.length === 0) {
    throw new ValidationError('both variants need at least one user with feedback');
  }
  const srm = sampleRatioMismatch(controlClusters.length, treatmentClusters.length);
  const diff = clusterRateDifferenceCi(controlClusters, treatmentClusters, settings);
  let verdict: Verdict;
  if (srm.mismatch) {
    verdict = 'invalid_assignment';
  } else if (Math.min(controlClusters.length, treatmentClusters.length) < minUsers) {
    verdict = 'insufficient_data';
  } else {
    verdict = decide(diff.lower, diff.upper, minEffect);
  }
  const sum = (clusters: readonly Cluster[]): number => clusters.reduce((acc, c) => acc + c.total, 0);
  return {
    control,
    treatment,
    users_control: controlClusters.length,
    users_treatment: treatmentClusters.length,
    events_control: sum(controlClusters),
    events_treatment: sum(treatmentClusters),
    ignored_events: ignored,
    control_rate: diff.control_rate,
    treatment_rate: diff.treatment_rate,
    estimate: diff.estimate,
    ci_lower: diff.lower,
    ci_upper: diff.upper,
    level: settings.level,
    iterations: settings.iterations,
    seed: settings.seed,
    srm_chi_square: srm.chi_square,
    srm_mismatch: srm.mismatch,
    min_users_per_arm: minUsers,
    min_effect: minEffect,
    verdict,
    scope: AB_SCOPE,
  };
}
