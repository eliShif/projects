/**
 * Small deterministic random source shared by the prompt-lab modules (seeded, salted, reproducible).
 * It is not cryptographic and not a model of real traffic.
 */
import { createHash } from 'node:crypto';

import { ValidationError } from './stats';

export function seedToUint32(seed: number | string, salt: string): number {
  if (typeof seed === 'number' && !Number.isInteger(seed)) {
    throw new ValidationError('seed must be an integer');
  }
  return createHash('sha256').update(`${salt}|${seed}`).digest().readUInt32BE(0);
}

export function mulberry32(initial: number): () => number {
  let a = initial >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Uniform [0, 1) generator derived from a seed and a salt. */
export function makeRng(seed: number | string, salt: string): () => number {
  return mulberry32(seedToUint32(seed, salt));
}
