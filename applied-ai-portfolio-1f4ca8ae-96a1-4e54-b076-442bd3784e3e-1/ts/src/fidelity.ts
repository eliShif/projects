/**
 * Prompt-fidelity scoring for generated images, computed from recorded annotations.
 *
 * An annotation is a structured description of one generated image (detected subject count, colours, style,
 * literal text, visible elements) produced by a human annotator or a separate vision model. This module does not
 * look at pixels and calls no model. Each annotation is checked against the `ImageSpec` that requested the image:
 * subject, exact count, required colours, style, literal text and absence of forbidden elements.
 *
 * Results are aggregated per prompt variant (pass rate with a Wilson interval, per-check rates, failure counts)
 * and two variants can be compared on the specs they share with a paired bootstrap.
 */
import { BootstrapOptions, decide, pairedBootstrapCi, Verdict } from './abtest';
import { ImageSpec } from './imageprompt';
import { ValidationError, wilson } from './stats';

export const CHECKS = ['subject', 'count', 'colors', 'style', 'text', 'forbidden'] as const;
export type Check = (typeof CHECKS)[number];

export interface ImageAnnotation {
  spec_id: string;
  variant: string;
  subject_present: boolean;
  subject_count: number;
  colors: string[];
  style: string;
  text: string | null;
  elements: string[];
}

const ANNOTATION_KEYS = new Set(['spec_id', 'variant', 'subject_present', 'subject_count', 'colors', 'style', 'text', 'elements']);
const NAME = /^[A-Za-z0-9_.-]{1,64}$/;

function wordList(value: unknown, name: string, maxItems: number): string[] {
  if (!Array.isArray(value) || value.length > maxItems) {
    throw new ValidationError(`${name} must be an array with at most ${maxItems} entries`);
  }
  return value.map((entry, index) => {
    if (typeof entry !== 'string' || entry.trim() === '' || entry.length > 40) {
      throw new ValidationError(`${name}[${index}] must be a non-empty string of at most 40 characters`);
    }
    return entry.trim().toLowerCase();
  });
}

function normalizeText(text: string): string {
  return text.trim().replace(/\s+/g, ' ');
}

export function validateAnnotation(raw: unknown): ImageAnnotation {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) {
    throw new ValidationError('annotation must be a JSON object');
  }
  const o = raw as Record<string, unknown>;
  for (const key of Object.keys(o)) {
    if (!ANNOTATION_KEYS.has(key)) {
      throw new ValidationError(`unknown annotation field '${key}'`);
    }
  }
  if (typeof o.spec_id !== 'string' || !NAME.test(o.spec_id)) {
    throw new ValidationError('spec_id must match [A-Za-z0-9_.-]{1,64}');
  }
  if (typeof o.variant !== 'string' || !NAME.test(o.variant)) {
    throw new ValidationError('variant must match [A-Za-z0-9_.-]{1,64}');
  }
  if (typeof o.subject_present !== 'boolean') {
    throw new ValidationError('subject_present must be a boolean');
  }
  const count = o.subject_count;
  if (typeof count !== 'number' || !Number.isInteger(count) || count < 0 || count > 99) {
    throw new ValidationError('subject_count must be an integer within [0, 99]');
  }
  if (o.subject_present !== count > 0) {
    throw new ValidationError('subject_present must agree with subject_count > 0');
  }
  if (typeof o.style !== 'string' || o.style.trim() === '') {
    throw new ValidationError('style must be a non-empty string');
  }
  let text: string | null = null;
  if (o.text !== null && o.text !== undefined) {
    if (typeof o.text !== 'string' || o.text.length > 200) {
      throw new ValidationError('text must be null or a string of at most 200 characters');
    }
    text = normalizeText(o.text);
  }
  return {
    spec_id: o.spec_id,
    variant: o.variant,
    subject_present: o.subject_present,
    subject_count: count,
    colors: wordList(o.colors ?? [], 'colors', 12),
    style: o.style.trim().toLowerCase(),
    text,
    elements: wordList(o.elements ?? [], 'elements', 50),
  };
}

export interface FidelityResult {
  spec_id: string;
  variant: string;
  checks: Record<Check, boolean | null>;
  applicable: number;
  passed: number;
  score: number;
  passed_all: boolean;
  failures: Check[];
}

/** Scores one annotation against its spec; a check is null when the spec does not request it. */
export function scoreAnnotation(spec: ImageSpec, annotation: ImageAnnotation): FidelityResult {
  if (spec.id !== annotation.spec_id) {
    throw new ValidationError(`annotation for '${annotation.spec_id}' does not belong to spec '${spec.id}'`);
  }
  const checks: Record<Check, boolean | null> = {
    subject: annotation.subject_present,
    count: annotation.subject_present && annotation.subject_count === spec.count,
    colors: spec.colors.length === 0 ? null : spec.colors.every((c) => annotation.colors.includes(c)),
    style: annotation.style === spec.style,
    text: spec.text_in_image === undefined ? null : annotation.text !== null && annotation.text === spec.text_in_image,
    forbidden: spec.forbidden.length === 0 ? null : spec.forbidden.every((f) => !annotation.elements.includes(f)),
  };
  let applicable = 0;
  let passed = 0;
  const failures: Check[] = [];
  for (const check of CHECKS) {
    const value = checks[check];
    if (value === null) {
      continue;
    }
    applicable += 1;
    if (value) {
      passed += 1;
    } else {
      failures.push(check);
    }
  }
  return {
    spec_id: spec.id,
    variant: annotation.variant,
    checks,
    applicable,
    passed,
    score: passed / applicable,
    passed_all: failures.length === 0,
    failures,
  };
}

/** Joins annotations to specs by id. Unknown spec ids and repeated (spec, variant) pairs are errors. */
export function scoreAll(specs: readonly ImageSpec[], annotations: readonly ImageAnnotation[]): FidelityResult[] {
  if (annotations.length === 0) {
    throw new ValidationError('at least one annotation is required');
  }
  const byId = new Map<string, ImageSpec>();
  for (const spec of specs) {
    if (byId.has(spec.id)) {
      throw new ValidationError(`duplicate spec id '${spec.id}'`);
    }
    byId.set(spec.id, spec);
  }
  const seen = new Set<string>();
  return annotations.map((annotation) => {
    const spec = byId.get(annotation.spec_id);
    if (spec === undefined) {
      throw new ValidationError(`annotation refers to unknown spec '${annotation.spec_id}'`);
    }
    const key = `${annotation.spec_id}\u0000${annotation.variant}`;
    if (seen.has(key)) {
      throw new ValidationError(`duplicate annotation for spec '${annotation.spec_id}' and variant '${annotation.variant}'`);
    }
    seen.add(key);
    return scoreAnnotation(spec, annotation);
  });
}

export interface VariantSummary {
  variant: string;
  n: number;
  pass_all_rate: number;
  pass_all_ci: [number, number];
  mean_score: number;
  per_check: Record<Check, { applicable: number; pass_rate: number | null }>;
  failure_counts: Record<Check, number>;
}

export function summarizeFidelity(results: readonly FidelityResult[]): VariantSummary[] {
  if (results.length === 0) {
    throw new ValidationError('no results to summarise');
  }
  const groups = new Map<string, FidelityResult[]>();
  for (const result of results) {
    const list = groups.get(result.variant) ?? [];
    list.push(result);
    groups.set(result.variant, list);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([variant, list]) => {
      const passedAll = list.filter((r) => r.passed_all).length;
      const perCheck = {} as Record<Check, { applicable: number; pass_rate: number | null }>;
      const failureCounts = {} as Record<Check, number>;
      for (const check of CHECKS) {
        const applicable = list.filter((r) => r.checks[check] !== null);
        const ok = applicable.filter((r) => r.checks[check] === true).length;
        perCheck[check] = { applicable: applicable.length, pass_rate: applicable.length === 0 ? null : ok / applicable.length };
        failureCounts[check] = applicable.length - ok;
      }
      return {
        variant,
        n: list.length,
        pass_all_rate: passedAll / list.length,
        pass_all_ci: wilson(passedAll, list.length),
        mean_score: list.reduce((acc, r) => acc + r.score, 0) / list.length,
        per_check: perCheck,
        failure_counts: failureCounts,
      };
    });
}

export interface PairedFidelityOptions extends BootstrapOptions {
  control: string;
  treatment: string;
  minSpecs?: number;
  minEffect?: number;
}

export interface PairedFidelityResult {
  control: string;
  treatment: string;
  specs_compared: number;
  specs_unmatched: number;
  control_pass_rate: number;
  treatment_pass_rate: number;
  treatment_only_pass: number;
  control_only_pass: number;
  estimate: number;
  ci_lower: number;
  ci_upper: number;
  min_specs: number;
  verdict: Exclude<Verdict, 'invalid_assignment'>;
}

/** Paired comparison on the specs annotated under both variants (metric: all applicable checks pass). */
export function compareFidelityPaired(results: readonly FidelityResult[], options: PairedFidelityOptions): PairedFidelityResult {
  const { control, treatment } = options;
  if (control === '' || treatment === '' || control === treatment) {
    throw new ValidationError('control and treatment must be two different non-empty variant names');
  }
  const minSpecs = options.minSpecs ?? 30;
  if (!Number.isInteger(minSpecs) || minSpecs < 2) {
    throw new ValidationError('minSpecs must be an integer >= 2');
  }
  const minEffect = options.minEffect ?? 0;
  const a = new Map<string, boolean>();
  const b = new Map<string, boolean>();
  for (const r of results) {
    if (r.variant === control) {
      a.set(r.spec_id, r.passed_all);
    } else if (r.variant === treatment) {
      b.set(r.spec_id, r.passed_all);
    }
  }
  if (a.size === 0 || b.size === 0) {
    throw new ValidationError('both variants need annotations');
  }
  const shared = [...a.keys()].filter((id) => b.has(id));
  if (shared.length < 2) {
    throw new ValidationError('the variants share fewer than two annotated specs');
  }
  const diffs = shared.map((id) => Number(b.get(id)) - Number(a.get(id)));
  const interval = pairedBootstrapCi(diffs, options);
  const passes = (m: Map<string, boolean>): number => shared.filter((id) => m.get(id) === true).length;
  const verdict = shared.length < minSpecs ? 'insufficient_data' : decide(interval.lower, interval.upper, minEffect);
  return {
    control,
    treatment,
    specs_compared: shared.length,
    specs_unmatched: a.size + b.size - 2 * shared.length,
    control_pass_rate: passes(a) / shared.length,
    treatment_pass_rate: passes(b) / shared.length,
    treatment_only_pass: diffs.filter((d) => d === 1).length,
    control_only_pass: diffs.filter((d) => d === -1).length,
    estimate: interval.estimate,
    ci_lower: interval.lower,
    ci_upper: interval.upper,
    min_specs: minSpecs,
    verdict,
  };
}
