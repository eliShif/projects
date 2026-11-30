/**
 * Cleaning of raw user-feedback events before they are used to compare prompt variants.
 *
 * Input is JSONL with one event per line: event_id, user_id, spec_id, variant, rating ('up' | 'down'), ts_ms.
 * Cleaning rules (all counted and reported, nothing is dropped silently):
 *   - lines that are not valid JSON, not objects, or fail field validation are rejected with a reason;
 *   - repeated identical events (same event_id and content) are removed as duplicates; a repeated event_id with
 *     different content is rejected as conflicting;
 *   - users who appear in more than one variant are removed entirely (cross-arm contamination);
 *   - several events for the same user, spec and variant collapse to the latest one (by ts_ms, then line order);
 *   - fields other than the six above (for example free-text comments) are never copied to the output.
 * If more than `maxRejectRatio` of the non-blank lines are rejected, cleaning fails instead of returning a
 * mostly-broken dataset.
 */
import { parseJsonlLenient, readTextFile, writeJsonlNoOverwrite } from './jsonl';
import { ValidationError } from './stats';

export interface FeedbackEvent {
  event_id: string;
  user_id: string;
  spec_id: string;
  variant: string;
  rating: 'up' | 'down';
  ts_ms: number;
}

export interface CleanOptions {
  variants: readonly string[];
  maxRejectRatio?: number;
  dropMultiArmUsers?: boolean;
}

export interface RejectedLine {
  line: number;
  reason: string;
}

export interface CleanReport {
  events: FeedbackEvent[];
  total_lines: number;
  kept: number;
  rejected: RejectedLine[];
  reject_reasons: Record<string, number>;
  duplicates_removed: number;
  superseded_removed: number;
  multi_arm_users_removed: number;
  multi_arm_events_removed: number;
}

const ID_PATTERN = /^[A-Za-z0-9_.:-]{1,64}$/;
const ID_FIELDS = ['event_id', 'user_id', 'spec_id', 'variant'] as const;

function parseEvent(raw: unknown, variants: readonly string[]): FeedbackEvent | string {
  if (typeof raw !== 'object' || raw === null || Array.isArray(raw)) {
    return 'not_object';
  }
  const o = raw as Record<string, unknown>;
  for (const key of [...ID_FIELDS, 'rating', 'ts_ms']) {
    if (o[key] === undefined || o[key] === null) {
      return `missing_field:${key}`;
    }
  }
  for (const key of ID_FIELDS) {
    const value = o[key];
    if (typeof value !== 'string' || !ID_PATTERN.test(value)) {
      return `bad_type:${key}`;
    }
  }
  if (o.rating !== 'up' && o.rating !== 'down') {
    return 'bad_rating';
  }
  if (typeof o.ts_ms !== 'number' || !Number.isFinite(o.ts_ms) || o.ts_ms < 0) {
    return 'bad_ts';
  }
  if (!variants.includes(o.variant as string)) {
    return 'unknown_variant';
  }
  return {
    event_id: o.event_id as string,
    user_id: o.user_id as string,
    spec_id: o.spec_id as string,
    variant: o.variant as string,
    rating: o.rating as 'up' | 'down',
    ts_ms: o.ts_ms as number,
  };
}

function sameEvent(a: FeedbackEvent, b: FeedbackEvent): boolean {
  return (
    a.event_id === b.event_id &&
    a.user_id === b.user_id &&
    a.spec_id === b.spec_id &&
    a.variant === b.variant &&
    a.rating === b.rating &&
    a.ts_ms === b.ts_ms
  );
}

interface Kept {
  event: FeedbackEvent;
  line: number;
}

export function cleanFeedback(text: string, options: CleanOptions): CleanReport {
  const { variants } = options;
  if (!Array.isArray(variants) || variants.length < 2 || new Set(variants).size !== variants.length) {
    throw new ValidationError('variants must list at least two distinct names');
  }
  const maxRejectRatio = options.maxRejectRatio ?? 0.2;
  if (!Number.isFinite(maxRejectRatio) || maxRejectRatio < 0 || maxRejectRatio > 1) {
    throw new ValidationError('maxRejectRatio must be within [0, 1]');
  }
  const dropMultiArm = options.dropMultiArmUsers ?? true;

  const { rows, errors, nonBlank } = parseJsonlLenient(text);
  if (nonBlank === 0) {
    throw new ValidationError('feedback: no events found');
  }
  const rejected: RejectedLine[] = errors.map((e) => ({ line: e.line, reason: e.error }));
  const staged: Kept[] = [];
  for (const row of rows) {
    const parsed = parseEvent(row.value, variants);
    if (typeof parsed === 'string') {
      rejected.push({ line: row.line, reason: parsed });
    } else {
      staged.push({ event: parsed, line: row.line });
    }
  }

  const byId = new Map<string, Kept>();
  let duplicates = 0;
  for (const item of staged) {
    const prior = byId.get(item.event.event_id);
    if (prior === undefined) {
      byId.set(item.event.event_id, item);
    } else if (sameEvent(prior.event, item.event)) {
      duplicates += 1;
    } else {
      rejected.push({ line: item.line, reason: 'conflicting_event_id' });
    }
  }
  rejected.sort((a, b) => a.line - b.line);
  const ratio = rejected.length / nonBlank;
  if (ratio > maxRejectRatio) {
    throw new ValidationError(
      `feedback: ${rejected.length} of ${nonBlank} lines rejected (${(ratio * 100).toFixed(1)}%), above the limit of ${(maxRejectRatio * 100).toFixed(1)}%`,
    );
  }

  let kept = [...byId.values()];
  let multiUsers = 0;
  let multiEvents = 0;
  if (dropMultiArm) {
    const arms = new Map<string, Set<string>>();
    for (const item of kept) {
      const set = arms.get(item.event.user_id) ?? new Set<string>();
      set.add(item.event.variant);
      arms.set(item.event.user_id, set);
    }
    const contaminated = new Set([...arms.entries()].filter(([, set]) => set.size > 1).map(([user]) => user));
    multiUsers = contaminated.size;
    const before = kept.length;
    kept = kept.filter((item) => !contaminated.has(item.event.user_id));
    multiEvents = before - kept.length;
  }

  const latest = new Map<string, Kept>();
  for (const item of kept) {
    const key = `${item.event.user_id}\u0000${item.event.spec_id}\u0000${item.event.variant}`;
    const prior = latest.get(key);
    if (prior === undefined || item.event.ts_ms >= prior.event.ts_ms) {
      latest.set(key, item);
    }
  }
  const superseded = kept.length - latest.size;
  const final = [...latest.values()].sort((a, b) => a.line - b.line);

  const reasons: Record<string, number> = {};
  for (const r of rejected) {
    reasons[r.reason] = (reasons[r.reason] ?? 0) + 1;
  }
  return {
    events: final.map((item) => item.event),
    total_lines: nonBlank,
    kept: final.length,
    rejected,
    reject_reasons: reasons,
    duplicates_removed: duplicates,
    superseded_removed: superseded,
    multi_arm_users_removed: multiUsers,
    multi_arm_events_removed: multiEvents,
  };
}

export function cleanFeedbackFile(file: string, options: CleanOptions): CleanReport {
  return cleanFeedback(readTextFile(file, 'feedback'), options);
}

/** Writes cleaned events as JSONL; refuses to overwrite an existing file. */
export function writeCleanedFeedback(file: string, events: readonly FeedbackEvent[]): number {
  return writeJsonlNoOverwrite(file, events);
}
