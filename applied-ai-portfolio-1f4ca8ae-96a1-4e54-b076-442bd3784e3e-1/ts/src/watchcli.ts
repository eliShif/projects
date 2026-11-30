/**
 * Command line entry point of the trace-window watch (offline replay of request traces against a baseline).
 *
 *   node dist/src/watchcli.js --selfcheck [--seed N]
 *   node dist/src/watchcli.js --write-demo DIR [--scenario NAME] [--seed N]
 *   node dist/src/watchcli.js --baseline FILE --current FILE [--window-ms MS] [--min-window N] [--min-baseline N]
 *
 * Exit codes: 0 ok, 4 warn, 3 alert, 5 insufficient_data (the analysis is not trustworthy), 2 invalid input or
 * arguments, 1 self-check failed.
 */
import { parseArgs } from 'node:util';

import { ValidationError } from './stats';
import { loadWatchJsonl, makeWatchConfig, Verdict, watch, WATCH_SCOPE, WatchConfig } from './tracewatch';
import { runWatchSelfCheck, WATCH_CONTROL, writeWatchDemo } from './watchsynthetic';

export const EXIT_CODES: Record<Verdict, number> = { ok: 0, warn: 4, alert: 3, insufficient_data: 5 };

function integerOption(raw: string | undefined, name: string, fallback: number): number {
  if (raw === undefined) {
    return fallback;
  }
  const value = Number(raw);
  if (raw.trim() === '' || !Number.isInteger(value)) {
    throw new ValidationError(`--${name} must be an integer, got '${raw}'`);
  }
  return value;
}

function print(value: unknown): void {
  process.stdout.write(`${JSON.stringify(value, null, 2)}\n`);
}

export function main(argv: readonly string[]): number {
  try {
    const { values } = parseArgs({
      args: [...argv],
      allowPositionals: false,
      strict: true,
      options: {
        selfcheck: { type: 'boolean' },
        'write-demo': { type: 'string' },
        scenario: { type: 'string' },
        baseline: { type: 'string' },
        current: { type: 'string' },
        seed: { type: 'string' },
        'window-ms': { type: 'string' },
        'min-window': { type: 'string' },
        'min-baseline': { type: 'string' },
      },
    });
    const modes = [
      values.selfcheck === true,
      values['write-demo'] !== undefined,
      values.baseline !== undefined || values.current !== undefined,
    ];
    if (modes.filter(Boolean).length !== 1) {
      throw new ValidationError('choose exactly one of --selfcheck, --write-demo DIR, or --baseline FILE with --current FILE');
    }
    const seed = integerOption(values.seed, 'seed', 17);

    if (values.selfcheck === true) {
      const summary = runWatchSelfCheck(seed);
      print(summary);
      return summary.all_passed ? 0 : 1;
    }
    if (values['write-demo'] !== undefined) {
      print({ written: writeWatchDemo(values['write-demo'], seed, values.scenario ?? WATCH_CONTROL), seed, scope: WATCH_SCOPE });
      return 0;
    }
    if (values.baseline === undefined || values.current === undefined) {
      throw new ValidationError('--baseline and --current are both required for a replay');
    }
    const overrides: Partial<WatchConfig> = {};
    if (values['window-ms'] !== undefined) {
      overrides.window_ms = integerOption(values['window-ms'], 'window-ms', 0);
    }
    if (values['min-window'] !== undefined) {
      overrides.min_window = integerOption(values['min-window'], 'min-window', 30);
    }
    if (values['min-baseline'] !== undefined) {
      overrides.min_baseline = integerOption(values['min-baseline'], 'min-baseline', 100);
    }
    const report = watch(
      loadWatchJsonl(values.baseline, 'baseline'),
      loadWatchJsonl(values.current, 'current'),
      makeWatchConfig(overrides),
    );
    print(report);
    return EXIT_CODES[report.verdict];
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    process.stderr.write(`error: ${message}\n`);
    return 2;
  }
}

if (require.main === module) {
  process.exitCode = main(process.argv.slice(2));
}
