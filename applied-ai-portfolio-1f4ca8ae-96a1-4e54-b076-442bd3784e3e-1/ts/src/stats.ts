/**
 * Window statistics for the TypeScript LLM-ops monitor.
 *
 * Every definition mirrors `portfolio/llm_quality_ops.py` (linear percentile, reference-quantile PSI, two-sample
 * KS distance with an asymptotic critical value, Wilson interval) so that both implementations can be compared
 * on the same trace file.
 */

export class ValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'ValidationError';
  }
}

export function isNum(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function nonNegativeSample(values: readonly number[], name: string): number[] {
  if (values.length === 0 || values.some((v) => !isNum(v) || v < 0)) {
    throw new ValidationError(`${name} must be a nonempty array of finite non-negative numbers`);
  }
  return [...values];
}

function vector(values: readonly number[], name: string): number[] {
  if (values.length === 0 || values.some((v) => !isNum(v))) {
    throw new ValidationError(`${name} must be a nonempty sequence of finite numbers`);
  }
  return [...values];
}

function ascending(values: number[]): number[] {
  return values.sort((a, b) => a - b);
}

/** Linear-interpolation percentile (NumPy's default definition), q in [0, 100]. */
export function percentile(values: readonly number[], q: number): number {
  if (!isNum(q) || q < 0 || q > 100) {
    throw new ValidationError('q must be within [0, 100]');
  }
  const ordered = ascending(nonNegativeSample(values, 'values'));
  const point = (q / 100) * (ordered.length - 1);
  const lo = Math.floor(point);
  const hi = Math.ceil(point);
  return ordered[lo] + (ordered[hi] - ordered[lo]) * (point - lo);
}

export function median(values: readonly number[]): number {
  const ordered = ascending(nonNegativeSample(values, 'values'));
  const mid = ordered.length >> 1;
  return ordered.length % 2 === 1 ? ordered[mid] : (ordered[mid - 1] + ordered[mid]) / 2;
}

export interface LatencyStats {
  count: number;
  p50_ms: number;
  p95_ms: number;
  p99_ms: number;
}

export function latencyStats(values: readonly number[]): LatencyStats {
  return {
    count: values.length,
    p50_ms: median(values),
    p95_ms: percentile(values, 95),
    p99_ms: percentile(values, 99),
  };
}

/** Wilson score interval for a proportion (z defaults to the 95% two-sided value). */
export function wilson(successes: number, total: number, z = 1.959963984540054): [number, number] {
  if (!(total > 0) || !(successes >= 0) || successes > total) {
    throw new ValidationError('Require 0 <= successes <= total and total > 0');
  }
  const p = successes / total;
  const d = 1 + (z * z) / total;
  const c = (p + (z * z) / (2 * total)) / d;
  const w = (z * Math.sqrt((p * (1 - p)) / total + (z * z) / (4 * total * total))) / d;
  return [Math.max(0, c - w), Math.min(1, c + w)];
}

const f64 = new Float64Array(1);
const i64 = new BigInt64Array(f64.buffer);

/** Smallest double strictly greater than x (like numpy.nextafter(x, +inf)). */
export function nextUp(x: number): number {
  if (Number.isNaN(x) || x === Infinity) {
    return x;
  }
  if (x === 0) {
    return Number.MIN_VALUE;
  }
  f64[0] = x;
  i64[0] = x > 0 ? i64[0] + 1n : i64[0] - 1n;
  return f64[0];
}

/** NumPy's default ("linear") quantile on an ascending array. */
function quantileSorted(sorted: readonly number[], q: number): number {
  const position = (sorted.length - 1) * q;
  const previous = Math.floor(position);
  const next = Math.min(previous + 1, sorted.length - 1);
  const gamma = position - previous;
  const a = sorted[previous];
  const b = sorted[next];
  const diff = b - a;
  return gamma >= 0.5 ? b - diff * (1 - gamma) : a + diff * gamma;
}

/** Number of elements of an ascending array that are <= x (NumPy searchsorted, side='right'). */
function upperBound(sorted: readonly number[], x: number): number {
  let lo = 0;
  let hi = sorted.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (sorted[mid] <= x) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }
  return lo;
}

/** Population stability index with reference-quantile bins; a constant reference gets below/equal/above bins. */
export function psi(reference: readonly number[], current: readonly number[], bins = 5, eps = 1e-4): number {
  const ref = ascending(vector(reference, 'reference'));
  const cur = vector(current, 'current');
  if (!Number.isInteger(bins) || bins < 2) {
    throw new ValidationError('bins must be an integer >= 2');
  }
  let edges: number[];
  if (ref[ref.length - 1] - ref[0] === 0) {
    edges = [ref[0], nextUp(ref[0])];
  } else {
    const step = 1 / bins;
    const quantiles: number[] = [];
    for (let i = 1; i < bins; i += 1) {
      quantiles.push(quantileSorted(ref, i * step));
    }
    edges = [...new Set(quantiles)].sort((a, b) => a - b);
  }
  const k = edges.length + 1;
  const share = (values: readonly number[]): number[] => {
    const counts = new Array<number>(k).fill(0);
    for (const v of values) {
      counts[upperBound(edges, v)] += 1;
    }
    return counts.map((c) => Math.max(c / values.length, eps));
  };
  const pRef = share(ref);
  const pCur = share(cur);
  let total = 0;
  for (let i = 0; i < k; i += 1) {
    total += (pCur[i] - pRef[i]) * Math.log(pCur[i] / pRef[i]);
  }
  return total;
}

/** Two-sample Kolmogorov-Smirnov distance (maximum ECDF difference). */
export function ksStatistic(a: readonly number[], b: readonly number[]): number {
  const sa = ascending(vector(a, 'a'));
  const sb = ascending(vector(b, 'b'));
  let best = 0;
  for (const x of [...sa, ...sb]) {
    best = Math.max(best, Math.abs(upperBound(sa, x) / sa.length - upperBound(sb, x) / sb.length));
  }
  return best;
}

/** Asymptotic two-sample critical distance at significance alpha. */
export function ksCritical(n: number, m: number, alpha: number): number {
  if (!(n >= 1) || !(m >= 1) || !(alpha > 0 && alpha < 1)) {
    throw new ValidationError('need n, m >= 1 and 0 < alpha < 1');
  }
  return Math.sqrt(-0.5 * Math.log(alpha / 2)) * Math.sqrt((n + m) / (n * m));
}
