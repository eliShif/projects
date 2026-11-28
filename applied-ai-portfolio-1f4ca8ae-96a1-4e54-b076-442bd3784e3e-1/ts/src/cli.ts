/**
 * Command line entry point.
 *
 *   node dist/src/cli.js --selfcheck [--seed N]
 *   node dist/src/cli.js --write-fixture FILE [--scenario NAME] [--seed N]
 *   node dist/src/cli.js --replay FILE --reference-count N [--window-ms MS]
 *
 * Exit codes: 0 healthy (or self-check passed), 3 alert on replay, 2 invalid input or arguments,
 * 1 self-check failed.
 */
import { parseArgs } from 'node:util';

import { DEFAULT_WINDOW_MS, replayTraceFile } from './replay';
import { SCOPE } from './monitor';
import { ValidationError } from './stats';
import { exportTracesJsonl, spansFromRecords } from './traces';
import { CONTROL, runSelfCheck, scenarioStream } from './synthetic';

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

function numberOption(raw: string | undefined, name: string, fallback: number): number {
  if (raw === undefined) {
    return fallback;
  }
  const value = Number(raw);
  if (raw.trim() === '' || !Number.isFinite(value)) {
    throw new ValidationError(`--${name} must be a number, got '${raw}'`);
  }
  return value;
}

export function main(argv: readonly string[]): number {
  try {
    const { values } = parseArgs({
      args: [...argv],
      allowPositionals: false,
      strict: true,
      options: {
        selfcheck: { type: 'boolean' },
        seed: { type: 'string' },
        replay: { type: 'string' },
        'reference-count': { type: 'string' },
        'window-ms': { type: 'string' },
        'write-fixture': { type: 'string' },
        scenario: { type: 'string' },
      },
    });
    const modes = [values.selfcheck === true, values.replay !== undefined, values['write-fixture'] !== undefined];
    if (modes.filter(Boolean).length !== 1) {
      throw new ValidationError('choose exactly one of --selfcheck, --replay FILE, --write-fixture FILE');
    }
    const seed = integerOption(values.seed, 'seed', 17);
    if (values.replay !== undefined) {
      const result = replayTraceFile(
        values.replay,
        integerOption(values['reference-count'], 'reference-count', 600),
        numberOption(values['window-ms'], 'window-ms', DEFAULT_WINDOW_MS),
      );
      process.stdout.write(`${JSON.stringify(result, null, 2)}\n`);
      return result.status === 'alert' ? 3 : 0;
    }
    if (values['write-fixture'] !== undefined) {
      const scenario = values.scenario ?? CONTROL;
      const { all } = scenarioStream(seed, scenario);
      const spans = spansFromRecords(all, `fixture-${scenario}-${seed}`);
      const written = exportTracesJsonl(spans, values['write-fixture']);
      process.stdout.write(
        `${JSON.stringify({ written: values['write-fixture'], spans: written, records: all.length, scenario, seed, scope: SCOPE }, null, 2)}\n`,
      );
      return 0;
    }
    const summary = runSelfCheck(seed);
    process.stdout.write(`${JSON.stringify(summary, null, 2)}\n`);
    return summary.all_passed ? 0 : 1;
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    process.stderr.write(`error: ${message}\n`);
    return 2;
  }
}

if (require.main === module) {
  process.exitCode = main(process.argv.slice(2));
}
