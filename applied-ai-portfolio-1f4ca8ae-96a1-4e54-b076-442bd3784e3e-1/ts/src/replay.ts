/**
 * Replay a recorded trace file through the monitor. The result has the same shape as the output of
 * `python -m portfolio.llm_quality_ops --replay`, which is what the parity tests compare.
 */
import { makeConfig, monitor, SCOPE } from './monitor';
import { ValidationError } from './stats';
import { loadTracesJsonl, RequestRecord, recordsFromSpans } from './traces';

export interface ReplayAlert {
  window_index: number;
  kind: string;
  metric: string;
  observed: number;
  threshold: number;
  direction: 'up' | 'down';
}

export interface ReplayResult {
  status: 'ok' | 'alert';
  alert_kinds: string[];
  alerts: ReplayAlert[];
  windows: number;
  scope: string;
}

export const DEFAULT_WINDOW_MS = 20000;

export function replayRecords(
  records: readonly RequestRecord[],
  referenceCount: number,
  windowMs = DEFAULT_WINDOW_MS,
): ReplayResult {
  if (!Number.isInteger(referenceCount) || !(referenceCount > 0 && referenceCount < records.length)) {
    throw new ValidationError(`reference-count must be between 1 and ${records.length - 1}, got ${referenceCount}`);
  }
  const report = monitor(
    records.slice(0, referenceCount),
    records.slice(referenceCount),
    makeConfig({ window_ms: windowMs, min_reference: Math.min(100, referenceCount) }),
  );
  return {
    status: report.status,
    alert_kinds: report.alert_kinds,
    alerts: report.alerts.map((a) => ({
      window_index: a.window_index,
      kind: a.kind,
      metric: a.metric,
      observed: a.observed,
      threshold: a.threshold,
      direction: a.direction,
    })),
    windows: report.windows.length,
    scope: SCOPE,
  };
}

export function replayTraceFile(file: string, referenceCount: number, windowMs = DEFAULT_WINDOW_MS): ReplayResult {
  return replayRecords(recordsFromSpans(loadTracesJsonl(file)), referenceCount, windowMs);
}
