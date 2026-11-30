/**
 * Image-generation prompt contract and compiler (offline, no image model is called).
 *
 * A structured `ImageSpec` (subject, exact count, required colours, style, optional literal text, forbidden
 * elements, aspect ratio) is validated against a strict contract and compiled into a prompt string by one of
 * several versioned templates. Compilation is deterministic, enforces a token budget with an explicit and
 * recorded drop order (nothing is truncated silently), and derives a reproducible per-spec generation seed.
 *
 * The compiled prompts are meant to be sent to an image model by a separate component; whether a prompt
 * version produces more faithful images is measured by `fidelity.ts` on recorded annotations, not asserted here.
 */
import { createHash } from 'node:crypto';

import { seedToUint32 } from './rng';
import { ValidationError } from './stats';

export const STYLES = ['photo', 'illustration', 'watercolor', '3d_render', 'flat_vector'] as const;
export type Style = (typeof STYLES)[number];

export const ASPECT_RATIOS = ['1:1', '4:3', '3:4', '16:9', '9:16'] as const;
export type AspectRatio = (typeof ASPECT_RATIOS)[number];

export const PROMPT_VERSIONS = ['v1_plain', 'v2_structured', 'v3_constraint_first'] as const;
export type PromptVersion = (typeof PROMPT_VERSIONS)[number];

export const DEFAULT_MAX_TOKENS = 75;

export interface ImageSpec {
  id: string;
  subject: string;
  count: number;
  colors: string[];
  style: Style;
  scene: string;
  text_in_image?: string;
  forbidden: string[];
  aspect_ratio: AspectRatio;
}

export interface CompiledPrompt {
  spec_id: string;
  version: PromptVersion;
  prompt: string;
  negative_prompt: string;
  aspect_ratio: AspectRatio;
  seed: number;
  token_estimate: number;
  dropped: string[];
  prompt_sha256: string;
}

export interface CompileOptions {
  maxTokens?: number;
  baseSeed?: number;
}

const SPEC_KEYS = new Set(['id', 'subject', 'count', 'colors', 'style', 'scene', 'text_in_image', 'forbidden', 'aspect_ratio']);
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/;
const SAFE_TEXT = /^[\p{L}\p{N}][\p{L}\p{N} '\-,.!?&:]*$/u;
const SAFE_COLOR = /^[a-z][a-z -]*$/;
const SAFE_ID = /^[A-Za-z0-9_.-]{1,64}$/;

/** Trims, collapses inner whitespace and checks length and character set (no quotes, semicolons or control characters). */
export function cleanText(value: unknown, name: string, min: number, max: number): string {
  if (typeof value !== 'string') {
    throw new ValidationError(`${name} must be a string`);
  }
  if (CONTROL_CHARS.test(value)) {
    throw new ValidationError(`${name} must not contain control characters or line breaks`);
  }
  const text = value.trim().replace(/\s+/g, ' ');
  if (text.length < min || text.length > max) {
    throw new ValidationError(`${name} must have between ${min} and ${max} characters`);
  }
  if (!SAFE_TEXT.test(text)) {
    throw new ValidationError(`${name} contains characters outside letters, digits, spaces and - ' , . ! ? & :`);
  }
  return text;
}

function distinctList(value: unknown, name: string, maxItems: number, maxLength: number, colorLike: boolean): string[] {
  if (value === undefined || value === null) {
    return [];
  }
  if (!Array.isArray(value) || value.length > maxItems) {
    throw new ValidationError(`${name} must be an array with at most ${maxItems} entries`);
  }
  const items = value.map((entry, index) => {
    const text = cleanText(entry, `${name}[${index}]`, 1, maxLength).toLowerCase();
    if (colorLike && !SAFE_COLOR.test(text)) {
      throw new ValidationError(`${name}[${index}] must be lowercase letters, spaces or hyphens`);
    }
    return text;
  });
  if (new Set(items).size !== items.length) {
    throw new ValidationError(`${name} must not contain duplicates`);
  }
  return items;
}

/** Strict validation of a raw object against the image-spec contract; unknown keys are rejected. */
export function validateSpec(raw: unknown): ImageSpec {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) {
    throw new ValidationError('spec must be a JSON object');
  }
  const o = raw as Record<string, unknown>;
  for (const key of Object.keys(o)) {
    if (!SPEC_KEYS.has(key)) {
      throw new ValidationError(`unknown spec field '${key}'`);
    }
  }
  if (typeof o.id !== 'string' || !SAFE_ID.test(o.id)) {
    throw new ValidationError('id must match [A-Za-z0-9_.-]{1,64}');
  }
  const id = o.id;
  const subject = cleanText(o.subject, 'subject', 1, 80);
  const count = o.count;
  if (typeof count !== 'number' || !Number.isInteger(count) || count < 1 || count > 12) {
    throw new ValidationError('count must be an integer within [1, 12]');
  }
  const colors = distinctList(o.colors, 'colors', 4, 24, true);
  if (typeof o.style !== 'string' || !(STYLES as readonly string[]).includes(o.style)) {
    throw new ValidationError(`style must be one of ${STYLES.join(', ')}`);
  }
  const style = o.style as Style;
  const scene = o.scene === undefined || o.scene === '' ? '' : cleanText(o.scene, 'scene', 1, 120);
  const textInImage = o.text_in_image === undefined || o.text_in_image === null ? undefined : cleanText(o.text_in_image, 'text_in_image', 1, 40);
  const forbidden = distinctList(o.forbidden, 'forbidden', 8, 40, false);
  const conflict = forbidden.find((item) => item === subject.toLowerCase() || colors.includes(item));
  if (conflict !== undefined) {
    throw new ValidationError(`forbidden entry '${conflict}' conflicts with a required subject or colour`);
  }
  const aspect = o.aspect_ratio === undefined ? '1:1' : o.aspect_ratio;
  if (typeof aspect !== 'string' || !(ASPECT_RATIOS as readonly string[]).includes(aspect)) {
    throw new ValidationError(`aspect_ratio must be one of ${ASPECT_RATIOS.join(', ')}`);
  }
  const spec: ImageSpec = { id, subject, count, colors, style, scene, forbidden, aspect_ratio: aspect as AspectRatio };
  if (textInImage !== undefined) {
    spec.text_in_image = textInImage;
  }
  return spec;
}

/** Rough token count (words, numbers and punctuation marks). It is an estimate, not a tokenizer of any model. */
export function estimateTokens(text: string): number {
  const matches = text.match(/[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu);
  return matches === null ? 0 : matches.length;
}

const STYLE_PHRASE: Record<Style, string> = {
  photo: 'photo',
  illustration: 'illustration',
  watercolor: 'watercolor painting',
  '3d_render': '3d render',
  flat_vector: 'flat vector illustration',
};

interface Part {
  key: string;
  text: string;
  /** 0 = never dropped; a larger rank is dropped earlier when the token budget is exceeded. */
  rank: number;
}

function buildParts(spec: ImageSpec, version: PromptVersion): { parts: Part[]; separator: string; negative: string } {
  const style = STYLE_PHRASE[spec.style];
  const parts: Part[] = [];
  if (version === 'v1_plain') {
    parts.push({ key: 'core', text: `${style} of ${spec.count} ${spec.subject}`, rank: 0 });
    if (spec.colors.length > 0) {
      parts.push({ key: 'colors', text: `colors ${spec.colors.join(', ')}`, rank: 2 });
    }
    if (spec.scene !== '') {
      parts.push({ key: 'scene', text: spec.scene, rank: 3 });
    }
    if (spec.text_in_image !== undefined) {
      parts.push({ key: 'text', text: `with the text ${spec.text_in_image}`, rank: 1 });
    }
    return { parts, separator: ', ', negative: '' };
  }
  if (version === 'v2_structured') {
    parts.push({ key: 'subject', text: `Subject: ${spec.subject}`, rank: 0 });
    parts.push({ key: 'count', text: `Count: exactly ${spec.count}`, rank: 0 });
    if (spec.text_in_image !== undefined) {
      parts.push({ key: 'text', text: `Text: "${spec.text_in_image}" rendered exactly`, rank: 0 });
    }
    if (spec.colors.length > 0) {
      parts.push({ key: 'colors', text: `Colors: ${spec.colors.join(', ')}`, rank: 1 });
    }
    parts.push({ key: 'style', text: `Style: ${style}`, rank: 2 });
    if (spec.scene !== '') {
      parts.push({ key: 'scene', text: `Scene: ${spec.scene}`, rank: 4 });
    }
    if (spec.forbidden.length > 0) {
      parts.push({ key: 'avoid', text: `Avoid: ${spec.forbidden.join(', ')}`, rank: 3 });
    }
    return { parts, separator: '; ', negative: '' };
  }
  parts.push({ key: 'core', text: `exactly ${spec.count} ${spec.subject}`, rank: 0 });
  if (spec.text_in_image !== undefined) {
    parts.push({ key: 'text', text: `text "${spec.text_in_image}" exactly`, rank: 0 });
  }
  if (spec.colors.length > 0) {
    parts.push({ key: 'colors', text: `colors: ${spec.colors.join(', ')}`, rank: 1 });
  }
  parts.push({ key: 'style', text: style, rank: 2 });
  if (spec.scene !== '') {
    parts.push({ key: 'scene', text: spec.scene, rank: 3 });
  }
  return { parts, separator: ', ', negative: spec.forbidden.join(', ') };
}

function checkOptions(options: CompileOptions): { maxTokens: number; baseSeed: number } {
  const maxTokens = options.maxTokens ?? DEFAULT_MAX_TOKENS;
  const baseSeed = options.baseSeed ?? 0;
  if (!Number.isInteger(maxTokens) || maxTokens < 8 || maxTokens > 512) {
    throw new ValidationError('maxTokens must be an integer within [8, 512]');
  }
  if (!Number.isInteger(baseSeed)) {
    throw new ValidationError('baseSeed must be an integer');
  }
  return { maxTokens, baseSeed };
}

/**
 * Compiles one validated spec. When the prompt exceeds the token budget, the part with the highest drop rank is
 * removed first and its key is recorded in `dropped`; if only never-dropped parts remain, compilation fails.
 */
export function compilePrompt(spec: ImageSpec, version: PromptVersion, options: CompileOptions = {}): CompiledPrompt {
  if (!(PROMPT_VERSIONS as readonly string[]).includes(version)) {
    throw new ValidationError(`unknown prompt version '${String(version)}'`);
  }
  const { maxTokens, baseSeed } = checkOptions(options);
  const { parts, separator, negative } = buildParts(spec, version);
  const dropped: string[] = [];
  let text = parts.map((p) => p.text).join(separator);
  while (estimateTokens(text) > maxTokens) {
    let victim = -1;
    let victimRank = 0;
    for (let index = 0; index < parts.length; index += 1) {
      if (parts[index].rank > 0 && parts[index].rank >= victimRank) {
        victim = index;
        victimRank = parts[index].rank;
      }
    }
    if (victim === -1) {
      throw new ValidationError(
        `spec '${spec.id}' needs ${estimateTokens(text)} tokens for its mandatory parts, above the budget of ${maxTokens}`,
      );
    }
    dropped.push(parts[victim].key);
    parts.splice(victim, 1);
    text = parts.map((p) => p.text).join(separator);
  }
  const seed = seedToUint32(`${baseSeed}|${spec.id}|${version}`, 'imgseed');
  const digest = createHash('sha256')
    .update(JSON.stringify([version, text, negative, spec.aspect_ratio, seed]))
    .digest('hex');
  return {
    spec_id: spec.id,
    version,
    prompt: text,
    negative_prompt: negative,
    aspect_ratio: spec.aspect_ratio,
    seed,
    token_estimate: estimateTokens(text),
    dropped,
    prompt_sha256: digest,
  };
}

export interface CompiledBatch {
  version: PromptVersion;
  prompts: CompiledPrompt[];
  digest: string;
  specs_with_dropped_parts: number;
}

/** Validates and compiles a batch; duplicate spec ids and empty batches are errors. The digest covers every prompt. */
export function compileBatch(rawSpecs: readonly unknown[], version: PromptVersion, options: CompileOptions = {}): CompiledBatch {
  if (rawSpecs.length === 0) {
    throw new ValidationError('at least one spec is required');
  }
  const seen = new Set<string>();
  const prompts = rawSpecs.map((raw, index) => {
    let spec: ImageSpec;
    try {
      spec = validateSpec(raw);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      throw new ValidationError(`spec #${index + 1}: ${message}`);
    }
    if (seen.has(spec.id)) {
      throw new ValidationError(`duplicate spec id '${spec.id}'`);
    }
    seen.add(spec.id);
    return compilePrompt(spec, version, options);
  });
  const digest = createHash('sha256').update(prompts.map((p) => p.prompt_sha256).join('\n')).digest('hex');
  return { version, prompts, digest, specs_with_dropped_parts: prompts.filter((p) => p.dropped.length > 0).length };
}
