/**
 * Span-style JSONL traces: strict validation, loading, export and conversion to monitor records.
 *
 * The span layout matches `portfolio/llm_quality_ops.py` (`llm.request` root span with an `llm.generate` child),
 * so a file written by either implementation can be loaded by the other.
 */
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import * as path from 'node:path';

import { isNum, ValidationError } from './stats';

export const REQUEST_SPAN = 'llm.request';
export const GENERATE_SPAN = 'llm.generate';

export type Attributes = Record<string, unknown>;

export interface Span {
  trace_id: string;
  span_id: string;
  parent_span_id: string | null;
  name: string;
  start_ms: number;
  duration_ms: number;
  status: 'ok' | 'error';
  attributes: Attributes;
}

export interface RequestRecord {
  ts_ms: number;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  retrieval_score: number | null;
  invalid_citation: boolean;
  ungrounded: boolean;
  abstained: boolean;
  invalid_format: boolean;
}

export type FlagKey = 'invalid_citation' | 'ungrounded' | 'abstained' | 'invalid_format';

const NUMERIC_FIELDS = ['ts_ms', 'latency_ms', 'input_tokens', 'output_tokens'] as const;
export const FLAG_FIELDS: readonly FlagKey[] = ['invalid_citation', 'ungrounded', 'abstained', 'invalid_format'];

export function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function nonEmptyString(value: unknown): boolean {
  return typeof value === 'string' && value.length > 0;
}

/** Check span shape, unique ids and parent links; throws ValidationError naming the first problem. */
export function validateSpans(spans: readonly unknown[]): Span[] {
  const seen = new Set<string>();
  for (let i = 0; i < spans.length; i += 1) {
    const span = spans[i];
    const where = `span ${i}`;
    if (!isPlainObject(span)) {
      throw new ValidationError(`${where}: not an object`);
    }
    for (const key of ['trace_id', 'span_id', 'name']) {
      if (!nonEmptyString(span[key])) {
        throw new ValidationError(`${where}: ${key} must be a non-empty string`);
      }
    }
    const parent = span.parent_span_id;
    if (parent !== undefined && parent !== null && typeof parent !== 'string') {
      throw new ValidationError(`${where}: parent_span_id must be a string or null`);
    }
    for (const key of ['start_ms', 'duration_ms']) {
      const value = span[key];
      if (!isNum(value) || value < 0) {
        throw new ValidationError(`${where}: ${key} must be a finite non-negative number`);
      }
    }
    if (span.status !== 'ok' && span.status !== 'error') {
      throw new ValidationError(`${where}: status must be "ok" or "error"`);
    }
    if (!isPlainObject(span.attributes)) {
      throw new ValidationError(`${where}: attributes must be an object`);
    }
    const key = JSON.stringify([span.trace_id, span.span_id]);
    if (seen.has(key)) {
      throw new ValidationError(`${where}: duplicate span id ${String(span.span_id)}`);
    }
    seen.add(key);
  }
  for (let i = 0; i < spans.length; i += 1) {
    const span = spans[i] as Record<string, unknown>;
    const parent = span.parent_span_id;
    if (typeof parent === 'string' && !seen.has(JSON.stringify([span.trace_id, parent]))) {
      throw new ValidationError(`span ${i}: parent ${parent} not found in trace ${String(span.trace_id)}`);
    }
  }
  return spans as unknown as Span[];
}

/** Parse JSONL text; errors carry the 1-based line number. Blank lines are skipped. */
export function parseTracesJsonl(text: string): Span[] {
  const spans: unknown[] = [];
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].trim() === '') {
      continue;
    }
    try {
      spans.push(JSON.parse(lines[i]));
    } catch {
      throw new ValidationError(`line ${i + 1}: invalid JSON`);
    }
  }
  if (spans.length === 0) {
    throw new ValidationError('trace file contains no spans');
  }
  try {
    return validateSpans(spans);
  } catch (error) {
    if (error instanceof ValidationError) {
      throw new ValidationError(`invalid trace file: ${error.message}`);
    }
    throw error;
  }
}

export function loadTracesJsonl(file: string): Span[] {
  return parseTracesJsonl(fs.readFileSync(file, 'utf8'));
}

function stable(value: unknown): string {
  if (value === null) {
    return 'null';
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      throw new ValidationError('non-finite number cannot be exported');
    }
    return JSON.stringify(value);
  }
  if (typeof value === 'string' || typeof value === 'boolean') {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => stable(item)).join(',')}]`;
  }
  if (typeof value === 'object') {
    const object = value as Record<string, unknown>;
    const keys = Object.keys(object)
      .filter((k) => object[k] !== undefined)
      .sort();
    return `{${keys.map((k) => `${JSON.stringify(k)}:${stable(object[k])}`).join(',')}}`;
  }
  throw new ValidationError(`cannot serialise a value of type ${typeof value}`);
}

/** Write one JSON span per line. Validates first and refuses to overwrite an existing file. */
export function exportTracesJsonl(spans: readonly Span[], file: string): number {
  if (spans.length === 0) {
    throw new ValidationError('no spans to export');
  }
  validateSpans(spans);
  const body = spans.map((span) => stable(span)).join('\n') + '\n';
  fs.mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
  fs.writeFileSync(file, body, { encoding: 'utf8', flag: 'wx' });
  return spans.length;
}

function digest(text: string, length: number): string {
  return createHash('sha256').update(text).digest('hex').slice(0, length);
}

/** One request trace: a root `llm.request` span and a child `llm.generate` span. */
export function requestSpans(
  traceKey: string,
  startMs: number,
  latencyMs: number,
  attributes: Attributes,
  modelId = 'unknown',
  simulated = false,
): Span[] {
  const traceId = digest(traceKey, 32);
  const rootId = digest(`${traceId}|root`, 16);
  const childId = digest(`${traceId}|generate`, 16);
  const root: Span = {
    trace_id: traceId,
    span_id: rootId,
    parent_span_id: null,
    name: REQUEST_SPAN,
    start_ms: startMs,
    duration_ms: latencyMs,
    status: attributes.invalid_format === true ? 'error' : 'ok',
    attributes: { ...attributes, simulated },
  };
  const child: Span = {
    trace_id: traceId,
    span_id: childId,
    parent_span_id: rootId,
    name: GENERATE_SPAN,
    start_ms: startMs,
    duration_ms: latencyMs,
    status: 'ok',
    attributes: {
      model: modelId,
      input_tokens: attributes.input_tokens ?? null,
      output_tokens: attributes.output_tokens ?? null,
    },
  };
  return [root, child];
}

export function validateRecord(record: unknown): RequestRecord {
  if (!isPlainObject(record)) {
    throw new ValidationError('record must be an object');
  }
  for (const key of NUMERIC_FIELDS) {
    const value = record[key];
    if (!isNum(value) || value < 0) {
      throw new ValidationError(`record field '${key}' must be a finite non-negative number`);
    }
  }
  for (const key of FLAG_FIELDS) {
    if (typeof record[key] !== 'boolean') {
      throw new ValidationError(`record field '${key}' must be a boolean`);
    }
  }
  const score = record.retrieval_score;
  if (score !== undefined && score !== null && !isNum(score)) {
    throw new ValidationError("record field 'retrieval_score' must be a finite number or null");
  }
  return {
    ts_ms: record.ts_ms as number,
    latency_ms: record.latency_ms as number,
    input_tokens: record.input_tokens as number,
    output_tokens: record.output_tokens as number,
    retrieval_score: score === undefined ? null : (score as number | null),
    invalid_citation: record.invalid_citation as boolean,
    ungrounded: record.ungrounded as boolean,
    abstained: record.abstained as boolean,
    invalid_format: record.invalid_format as boolean,
  };
}

/** Build monitor records from the root `llm.request` spans, ordered by start time. */
export function recordsFromSpans(spans: readonly unknown[]): RequestRecord[] {
  const records: RequestRecord[] = [];
  for (const span of validateSpans(spans)) {
    if (span.name !== REQUEST_SPAN) {
      continue;
    }
    const a = span.attributes;
    records.push(
      validateRecord({
        ts_ms: span.start_ms,
        latency_ms: span.duration_ms,
        input_tokens: a.input_tokens,
        output_tokens: a.output_tokens,
        retrieval_score: a.retrieval_score,
        invalid_citation: a.invalid_citation,
        ungrounded: a.ungrounded,
        abstained: a.abstained,
        invalid_format: a.invalid_format,
      }),
    );
  }
  if (records.length === 0) {
    throw new ValidationError(`no ${REQUEST_SPAN} spans found`);
  }
  return records.sort((x, y) => x.ts_ms - y.ts_ms);
}

export function spansFromRecords(
  records: readonly RequestRecord[],
  runId = 'replay',
  promptVersion = 'synthetic',
): Span[] {
  const spans: Span[] = [];
  records.forEach((raw, i) => {
    const r = validateRecord(raw);
    const attributes: Attributes = {
      prompt_version: promptVersion,
      input_tokens: r.input_tokens,
      output_tokens: r.output_tokens,
      retrieval_score: r.retrieval_score,
      invalid_citation: r.invalid_citation,
      ungrounded: r.ungrounded,
      abstained: r.abstained,
      invalid_format: r.invalid_format,
    };
    spans.push(...requestSpans(`${runId}|${i}`, r.ts_ms, r.latency_ms, attributes, 'synthetic-stream', true));
  });
  return spans;
}
