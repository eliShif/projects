/**
 * Seeded synthetic data and the finite self-check for the prompt lab.
 *
 * Everything here is synthetic. Annotation error rates per prompt version are ASSUMED numbers chosen so that the
 * evaluation machinery has a known effect to recover; they are not measurements of any image model, and the
 * self-check therefore validates the pipeline (contract, compiler, scoring, cleaning, statistics, guards) and
 * says nothing about which real prompt template produces better images.
 */
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

import { AB_SCOPE, analyzeFeedback, assignVariant } from './abtest';
import { cleanFeedback, FeedbackEvent } from './feedback';
import {
  compareFidelityPaired,
  ImageAnnotation,
  scoreAll,
  summarizeFidelity,
  validateAnnotation,
} from './fidelity';
import { ASPECT_RATIOS, compileBatch, compilePrompt, ImageSpec, PROMPT_VERSIONS, STYLES, validateSpec } from './imageprompt';
import { writeJsonlNoOverwrite } from './jsonl';
import { makeRng } from './rng';
import { ValidationError } from './stats';

const SUBJECTS = ['red fox', 'paper boat', 'glass bottle', 'street lamp', 'ceramic mug', 'wooden chair', 'small robot', 'hot air balloon'];
const COLORS = ['red', 'blue', 'green', 'yellow', 'white', 'black', 'orange', 'purple'];
const SCENES = ['on a foggy hill', 'in a quiet workshop', 'at sunrise', 'on a marble table', ''];
const TEXTS = ['OPEN', 'Fresh Bread', 'Hello', 'Lab 7'];
const FORBIDDEN = ['people', 'watermark', 'extra limbs', 'logo'];

function pick<T>(rng: () => number, items: readonly T[]): T {
  return items[Math.floor(rng() * items.length)];
}

function distinctPicks(rng: () => number, items: readonly string[], count: number): string[] {
  const out: string[] = [];
  while (out.length < count) {
    const item = pick(rng, items);
    if (!out.includes(item)) {
      out.push(item);
    }
  }
  return out;
}

/** Valid synthetic image specs (every spec passes the strict contract). */
export function syntheticSpecs(seed: number, n: number): ImageSpec[] {
  if (!Number.isInteger(n) || n < 1) {
    throw new ValidationError('n must be a positive integer');
  }
  const rng = makeRng(seed, 'specs');
  const specs: ImageSpec[] = [];
  for (let i = 0; i < n; i += 1) {
    const raw: Record<string, unknown> = {
      id: `spec-${i}`,
      subject: pick(rng, SUBJECTS),
      count: 1 + Math.floor(rng() * 5),
      colors: distinctPicks(rng, COLORS, 1 + Math.floor(rng() * 2)),
      style: pick(rng, STYLES),
      scene: pick(rng, SCENES),
      forbidden: distinctPicks(rng, FORBIDDEN, Math.floor(rng() * 3)),
      aspect_ratio: pick(rng, ASPECT_RATIOS),
    };
    if (rng() < 0.35) {
      raw.text_in_image = pick(rng, TEXTS);
    }
    specs.push(validateSpec(raw));
  }
  return specs;
}

/** Probability that a simulated annotation violates each check (ASSUMED values, see the module comment). */
export interface ErrorProfile {
  subject: number;
  count: number;
  colors: number;
  style: number;
  text: number;
  forbidden: number;
}

export const PROFILES: Record<string, ErrorProfile> = {
  v1_plain: { subject: 0.03, count: 0.35, colors: 0.25, style: 0.12, text: 0.55, forbidden: 0.2 },
  v2_structured: { subject: 0.03, count: 0.15, colors: 0.12, style: 0.06, text: 0.25, forbidden: 0.1 },
  v3_constraint_first: { subject: 0.03, count: 0.15, colors: 0.1, style: 0.06, text: 0.2, forbidden: 0.04 },
};

/** Simulated annotator output for each spec under one variant label and error profile. */
export function syntheticAnnotations(specs: readonly ImageSpec[], variant: string, profile: ErrorProfile, seed: number): ImageAnnotation[] {
  const rng = makeRng(seed, `annotations|${variant}`);
  return specs.map((spec) => {
    const present = rng() >= profile.subject;
    const countWrong = rng() < profile.count;
    const colorWrong = rng() < profile.colors;
    const styleWrong = rng() < profile.style;
    const textWrong = rng() < profile.text;
    const forbiddenSeen = spec.forbidden.map(() => rng() < profile.forbidden);
    const wrongCount = spec.count + (spec.count > 1 ? -1 : 1);
    const style = styleWrong ? STYLES[(STYLES.indexOf(spec.style) + 1) % STYLES.length] : spec.style;
    let text: string | null = null;
    if (present && spec.text_in_image !== undefined) {
      text = textWrong ? spec.text_in_image.slice(0, -1) : spec.text_in_image;
    }
    return validateAnnotation({
      spec_id: spec.id,
      variant,
      subject_present: present,
      subject_count: present ? (countWrong ? wrongCount : spec.count) : 0,
      colors: present ? (colorWrong ? [...spec.colors.slice(1), 'gray'] : [...spec.colors]) : [],
      style,
      text,
      elements: present ? ['background', ...spec.forbidden.filter((_, i) => forbiddenSeen[i])] : [],
    });
  });
}

export interface FeedbackDirt {
  malformed: number;
  missingField: number;
  badRating: number;
  unknownVariant: number;
  duplicates: number;
  superseded: number;
  multiArmUsers: number;
}

export interface FeedbackTruth {
  kept: number;
  rejected: number;
  reject_reasons: Record<string, number>;
  duplicates_removed: number;
  superseded_removed: number;
  multi_arm_users_removed: number;
  multi_arm_events_removed: number;
}

export interface FeedbackPlan {
  experiment: string;
  variants: readonly [string, string];
  users: number;
  upRates: readonly [number, number];
  dirt?: Partial<FeedbackDirt>;
}

/** Synthetic feedback lines with a known number of injected defects (the truth is returned for exact comparison). */
export function syntheticFeedback(seed: number, specIds: readonly string[], plan: FeedbackPlan): { lines: string[]; truth: FeedbackTruth } {
  if (specIds.length < 4) {
    throw new ValidationError('at least four spec ids are required');
  }
  if (!Number.isInteger(plan.users) || plan.users < 1) {
    throw new ValidationError('users must be a positive integer');
  }
  const dirt: FeedbackDirt = {
    malformed: 0,
    missingField: 0,
    badRating: 0,
    unknownVariant: 0,
    duplicates: 0,
    superseded: 0,
    multiArmUsers: 0,
    ...plan.dirt,
  };
  const [controlName, treatmentName] = plan.variants;
  const rng = makeRng(seed, 'feedback');
  const events: FeedbackEvent[] = [];
  let counter = 0;
  for (let u = 0; u < plan.users; u += 1) {
    const userId = `u${u}`;
    const variant = assignVariant(userId, plan.experiment, plan.variants);
    const rate = variant === controlName ? plan.upRates[0] : plan.upRates[1];
    const chosen = distinctPicks(rng, specIds, 2 + Math.floor(rng() * 3));
    for (const specId of chosen) {
      counter += 1;
      events.push({
        event_id: `e${counter}`,
        user_id: userId,
        spec_id: specId,
        variant,
        rating: rng() < rate ? 'up' : 'down',
        ts_ms: 1_000_000 + counter * 10,
      });
    }
  }
  if (dirt.duplicates + dirt.superseded > events.length) {
    throw new ValidationError('too many duplicate or superseded events requested');
  }
  const lines = events.map((e) => JSON.stringify(e));
  for (let i = 0; i < dirt.duplicates; i += 1) {
    lines.push(lines[i]);
  }
  for (let j = 0; j < dirt.superseded; j += 1) {
    const base = events[events.length - 1 - j];
    lines.push(JSON.stringify({ ...base, event_id: `s${j}`, ts_ms: 9_000_000 + j, rating: base.rating === 'up' ? 'down' : 'up' }));
  }
  for (let m = 0; m < dirt.multiArmUsers; m += 1) {
    for (const [offset, variant] of [controlName, treatmentName].entries()) {
      lines.push(
        JSON.stringify({ event_id: `m${m}-${offset}`, user_id: `mu${m}`, spec_id: specIds[0], variant, rating: 'up', ts_ms: 8_000_000 + m }),
      );
    }
  }
  for (let i = 0; i < dirt.malformed; i += 1) {
    lines.push('{"event_id": "bad');
  }
  for (let i = 0; i < dirt.missingField; i += 1) {
    lines.push(JSON.stringify({ event_id: `mf${i}`, spec_id: specIds[0], variant: controlName, rating: 'up', ts_ms: 1 }));
  }
  const base = { user_id: 'ux', spec_id: specIds[0], ts_ms: 1 };
  for (let i = 0; i < dirt.badRating; i += 1) {
    lines.push(JSON.stringify({ ...base, event_id: `br${i}`, variant: controlName, rating: 'meh' }));
  }
  for (let i = 0; i < dirt.unknownVariant; i += 1) {
    lines.push(JSON.stringify({ ...base, event_id: `uv${i}`, variant: 'v9_unknown', rating: 'up' }));
  }
  const reasons: Record<string, number> = {};
  const add = (reason: string, n: number): void => {
    if (n > 0) {
      reasons[reason] = n;
    }
  };
  add('invalid_json', dirt.malformed);
  add('missing_field:user_id', dirt.missingField);
  add('bad_rating', dirt.badRating);
  add('unknown_variant', dirt.unknownVariant);
  return {
    lines,
    truth: {
      kept: events.length,
      rejected: dirt.malformed + dirt.missingField + dirt.badRating + dirt.unknownVariant,
      reject_reasons: reasons,
      duplicates_removed: dirt.duplicates,
      superseded_removed: dirt.superseded,
      multi_arm_users_removed: dirt.multiArmUsers,
      multi_arm_events_removed: 2 * dirt.multiArmUsers,
    },
  };
}

export interface DemoFiles {
  specs: string;
  annotations: string;
  feedback: string;
}

/** Writes specs.jsonl, annotations.jsonl and feedback.jsonl (synthetic) into `dir`; refuses to overwrite any of them. */
export function writeDemoFiles(dir: string, seed: number): DemoFiles {
  const files: DemoFiles = {
    specs: path.join(dir, 'specs.jsonl'),
    annotations: path.join(dir, 'annotations.jsonl'),
    feedback: path.join(dir, 'feedback.jsonl'),
  };
  for (const file of Object.values(files)) {
    if (fs.existsSync(file)) {
      throw new ValidationError(`refusing to overwrite existing file '${file}'`);
    }
  }
  const specs = syntheticSpecs(seed, 80);
  const annotations = [
    ...syntheticAnnotations(specs, 'v1_plain', PROFILES.v1_plain, seed),
    ...syntheticAnnotations(specs, 'v2_structured', PROFILES.v2_structured, seed),
  ];
  const feedback = syntheticFeedback(
    seed,
    specs.map((s) => s.id),
    {
      experiment: DEMO_EXPERIMENT,
      variants: ['v1_plain', 'v2_structured'],
      users: 400,
      upRates: [0.45, 0.6],
      dirt: { malformed: 3, missingField: 2, badRating: 2, unknownVariant: 2, duplicates: 5, superseded: 4, multiArmUsers: 3 },
    },
  );
  writeJsonlNoOverwrite(files.specs, specs);
  writeJsonlNoOverwrite(files.annotations, annotations);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(files.feedback, `${feedback.lines.join('\n')}\n`, { encoding: 'utf8', flag: 'wx' });
  return files;
}

export const DEMO_EXPERIMENT = 'exp-prompt-v1-vs-v2';

export interface LabCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface LabSelfCheck {
  seed: number;
  all_passed: boolean;
  checks: LabCheck[];
  scope: string;
}

function expect(condition: boolean, message: string): void {
  if (!condition) {
    throw new Error(message);
  }
}

function canonical(value: Record<string, number>): string {
  return JSON.stringify(Object.entries(value).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)));
}

function check(name: string, body: () => string): LabCheck {
  try {
    return { name, passed: true, detail: body() };
  } catch (error) {
    return { name, passed: false, detail: error instanceof Error ? error.message : String(error) };
  }
}

function manualEvents(variant: string, users: number, prefix: string): FeedbackEvent[] {
  return Array.from({ length: users }, (_, i) => ({
    event_id: `${prefix}${i}`,
    user_id: `${prefix}-user-${i}`,
    spec_id: 'spec-0',
    variant,
    rating: (i % 2 === 0 ? 'up' : 'down') as 'up' | 'down',
    ts_ms: 1000 + i,
  }));
}

/** Finite self-check of the prompt lab on seeded synthetic data. */
export function runLabSelfCheck(seed = 17): LabSelfCheck {
  if (!Number.isInteger(seed)) {
    throw new ValidationError('seed must be an integer');
  }
  const specs = syntheticSpecs(seed, 300);
  const checks: LabCheck[] = [];

  checks.push(
    check('prompts_are_deterministic_and_within_budget', () => {
      const digests = new Set<string>();
      for (const version of PROMPT_VERSIONS) {
        const first = compileBatch(specs.slice(0, 60), version);
        const second = compileBatch(specs.slice(0, 60), version);
        expect(first.digest === second.digest, `${version} digest differs between two compilations`);
        expect(first.prompts.every((p) => p.token_estimate <= 75), `${version} exceeds the token budget`);
        digests.add(first.digest);
      }
      expect(digests.size === PROMPT_VERSIONS.length, 'prompt versions must produce different prompts');
      return `3 versions x 60 specs compiled twice with identical digests`;
    }),
  );

  checks.push(
    check('token_budget_drops_are_explicit', () => {
      const spec = validateSpec({
        id: 'budget-1',
        subject: 'red fox',
        count: 2,
        colors: ['red', 'white'],
        style: 'photo',
        scene: 'on a foggy hill',
        forbidden: ['people'],
      });
      const compiled = compilePrompt(spec, 'v2_structured', { maxTokens: 24 });
      expect(compiled.dropped.join(',') === 'scene', `expected only the scene to be dropped, got [${compiled.dropped.join(',')}]`);
      expect(compiled.token_estimate <= 24, 'compiled prompt exceeds the budget');
      let refused = false;
      try {
        compilePrompt(spec, 'v2_structured', { maxTokens: 8 });
      } catch (error) {
        refused = error instanceof ValidationError;
      }
      expect(refused, 'mandatory parts above the budget must be refused');
      return `scene dropped at budget 24 (${compiled.token_estimate} tokens); budget 8 refused`;
    }),
  );

  const annotationsV1 = syntheticAnnotations(specs, 'v1_plain', PROFILES.v1_plain, seed);
  const annotationsV2 = syntheticAnnotations(specs, 'v2_structured', PROFILES.v2_structured, seed);

  checks.push(
    check('identical_outcomes_give_no_verdict', () => {
      const copy = annotationsV1.map((a) => ({ ...a, variant: 'v1_copy' }));
      const results = scoreAll(specs, [...annotationsV1, ...copy]);
      const paired = compareFidelityPaired(results, { control: 'v1_plain', treatment: 'v1_copy', seed });
      expect(paired.verdict === 'inconclusive', `expected inconclusive, got ${paired.verdict}`);
      expect(paired.estimate === 0 && paired.ci_lower === 0 && paired.ci_upper === 0, 'identical outcomes must give a zero-width zero interval');
      return `${paired.specs_compared} specs, difference 0, verdict inconclusive`;
    }),
  );

  checks.push(
    check('fidelity_recovers_the_planted_difference', () => {
      const results = scoreAll(specs, [...annotationsV1, ...annotationsV2]);
      const paired = compareFidelityPaired(results, { control: 'v1_plain', treatment: 'v2_structured', seed });
      expect(paired.verdict === 'ship_treatment', `expected ship_treatment, got ${paired.verdict}`);
      expect(paired.estimate > 0.1, `estimated difference ${paired.estimate} is smaller than the planted one`);
      const summary = summarizeFidelity(results);
      const count = (v: string): number => summary.find((s) => s.variant === v)?.per_check.count.pass_rate ?? Number.NaN;
      expect(count('v2_structured') > count('v1_plain'), 'count check should be better under the planted v2 profile');
      return `pass-rate difference ${paired.estimate.toFixed(3)} (95% interval ${paired.ci_lower.toFixed(3)} to ${paired.ci_upper.toFixed(3)}), synthetic by construction`;
    }),
  );

  const plan: FeedbackPlan = {
    experiment: DEMO_EXPERIMENT,
    variants: ['v1_plain', 'v2_structured'],
    users: 600,
    upRates: [0.45, 0.6],
    dirt: { malformed: 5, missingField: 4, badRating: 3, unknownVariant: 3, duplicates: 10, superseded: 8, multiArmUsers: 6 },
  };
  const feedback = syntheticFeedback(seed, specs.map((s) => s.id), plan);
  let cleaned: ReturnType<typeof cleanFeedback> | undefined;

  checks.push(
    check('feedback_cleaning_matches_injected_defects', () => {
      cleaned = cleanFeedback(`${feedback.lines.join('\n')}\n`, { variants: plan.variants });
      const t = feedback.truth;
      expect(cleaned.rejected.length === t.rejected, `rejected ${cleaned.rejected.length} != injected ${t.rejected}`);
      expect(canonical(cleaned.reject_reasons) === canonical(t.reject_reasons), 'reject reasons differ from the injected ones');
      expect(cleaned.duplicates_removed === t.duplicates_removed, 'duplicate count differs');
      expect(cleaned.superseded_removed === t.superseded_removed, 'superseded count differs');
      expect(cleaned.multi_arm_users_removed === t.multi_arm_users_removed, 'multi-arm user count differs');
      expect(cleaned.multi_arm_events_removed === t.multi_arm_events_removed, 'multi-arm event count differs');
      expect(cleaned.kept === t.kept, `kept ${cleaned.kept} != expected ${t.kept}`);
      return `${cleaned.total_lines} lines -> ${cleaned.kept} events; defects found equal the injected ones`;
    }),
  );

  checks.push(
    check('ab_recovers_the_planted_feedback_effect', () => {
      expect(cleaned !== undefined, 'cleaning did not complete');
      const result = analyzeFeedback((cleaned as ReturnType<typeof cleanFeedback>).events, { control: 'v1_plain', treatment: 'v2_structured', seed });
      expect(!result.srm_mismatch, `unexpected assignment mismatch (chi-square ${result.srm_chi_square.toFixed(2)})`);
      expect(result.verdict === 'ship_treatment', `expected ship_treatment, got ${result.verdict}`);
      return `rates ${result.control_rate.toFixed(3)} vs ${result.treatment_rate.toFixed(3)}, interval ${result.ci_lower.toFixed(3)} to ${result.ci_upper.toFixed(3)}, users ${result.users_control}/${result.users_treatment}`;
    }),
  );

  checks.push(
    check('assignment_mismatch_blocks_the_verdict', () => {
      const events = [...manualEvents('A', 100, 'a'), ...manualEvents('B', 300, 'b')];
      const result = analyzeFeedback(events, { control: 'A', treatment: 'B', seed });
      expect(result.srm_mismatch && result.verdict === 'invalid_assignment', `expected invalid_assignment, got ${result.verdict}`);
      return `100 vs 300 users -> chi-square ${result.srm_chi_square.toFixed(1)}, verdict invalid_assignment`;
    }),
  );

  checks.push(
    check('small_samples_block_the_verdict', () => {
      const events = [...manualEvents('A', 10, 'a'), ...manualEvents('B', 10, 'b')];
      const result = analyzeFeedback(events, { control: 'A', treatment: 'B', seed });
      expect(result.verdict === 'insufficient_data', `expected insufficient_data, got ${result.verdict}`);
      return '10 vs 10 users -> insufficient_data';
    }),
  );

  checks.push(
    check('mostly_broken_feedback_is_refused', () => {
      const good = JSON.stringify(manualEvents('A', 1, 'g')[0]);
      const lines = [good, good.replace('"g0"', '"g1"'), 'not json', 'not json', 'not json'];
      let refused = false;
      try {
        cleanFeedback(lines.join('\n'), { variants: ['A', 'B'] });
      } catch (error) {
        refused = error instanceof ValidationError;
      }
      expect(refused, 'a file with most lines rejected must be refused');
      return '3 of 5 lines rejected -> refused';
    }),
  );

  checks.push(
    check('demo_files_are_not_overwritten', () => {
      const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'promptlab-selfcheck-'));
      try {
        writeDemoFiles(dir, seed);
        let refused = false;
        try {
          writeDemoFiles(dir, seed);
        } catch (error) {
          refused = error instanceof ValidationError;
        }
        expect(refused, 'second write must be refused');
        return 'second write into the same directory refused';
      } finally {
        fs.rmSync(dir, { recursive: true, force: true });
      }
    }),
  );

  return { seed, all_passed: checks.every((c) => c.passed), checks, scope: AB_SCOPE };
}
