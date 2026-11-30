/**
 * Command line entry point of the prompt lab (image-prompt contract, fidelity scoring, feedback cleaning, A/B).
 *
 *   node dist/src/labcli.js --selfcheck [--seed N]
 *   node dist/src/labcli.js --write-demo DIR [--seed N]
 *   node dist/src/labcli.js --compile SPECS.jsonl --version V [--max-tokens N] [--base-seed N] [--out FILE]
 *   node dist/src/labcli.js --clean FEEDBACK.jsonl --variants A,B [--max-reject-ratio R] [--out FILE]
 *   node dist/src/labcli.js --ab FEEDBACK.jsonl --control A --treatment B [--seed N] [--min-users N] [--min-effect X]
 *   node dist/src/labcli.js --fidelity SPECS.jsonl --annotations FILE --control A --treatment B [--seed N] [--min-specs N]
 *
 * Exit codes: 0 success (a verdict of ship_treatment, keep_control or inconclusive counts as success),
 * 3 the analysis ran but is not trustworthy (insufficient_data or invalid_assignment), 2 invalid input or
 * arguments, 1 self-check failed.
 */
import { parseArgs } from 'node:util';

import { analyzeFeedback, AB_SCOPE } from './abtest';
import { cleanFeedbackFile, writeCleanedFeedback } from './feedback';
import { compareFidelityPaired, scoreAll, summarizeFidelity, validateAnnotation } from './fidelity';
import { compileBatch, ImageSpec, PROMPT_VERSIONS, PromptVersion, validateSpec } from './imageprompt';
import { parseJsonlStrict, readTextFile, writeJsonlNoOverwrite } from './jsonl';
import { runLabSelfCheck, writeDemoFiles } from './labsynthetic';
import { ValidationError } from './stats';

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

function required(raw: string | undefined, name: string): string {
  if (raw === undefined || raw === '') {
    throw new ValidationError(`--${name} is required for this mode`);
  }
  return raw;
}

function loadSpecs(file: string): ImageSpec[] {
  return parseJsonlStrict(readTextFile(file, 'specs'), 'specs').map((row) => {
    try {
      return validateSpec(row.value);
    } catch (error) {
      throw new ValidationError(`specs line ${row.line}: ${error instanceof Error ? error.message : String(error)}`);
    }
  });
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
        compile: { type: 'string' },
        clean: { type: 'string' },
        ab: { type: 'string' },
        fidelity: { type: 'string' },
        annotations: { type: 'string' },
        version: { type: 'string' },
        variants: { type: 'string' },
        control: { type: 'string' },
        treatment: { type: 'string' },
        seed: { type: 'string' },
        'base-seed': { type: 'string' },
        'max-tokens': { type: 'string' },
        'max-reject-ratio': { type: 'string' },
        'min-users': { type: 'string' },
        'min-specs': { type: 'string' },
        'min-effect': { type: 'string' },
        out: { type: 'string' },
      },
    });
    const modes = [
      values.selfcheck === true,
      values['write-demo'] !== undefined,
      values.compile !== undefined,
      values.clean !== undefined,
      values.ab !== undefined,
      values.fidelity !== undefined,
    ];
    if (modes.filter(Boolean).length !== 1) {
      throw new ValidationError('choose exactly one of --selfcheck, --write-demo, --compile, --clean, --ab, --fidelity');
    }
    const seed = integerOption(values.seed, 'seed', 17);

    if (values.selfcheck === true) {
      const summary = runLabSelfCheck(seed);
      print(summary);
      return summary.all_passed ? 0 : 1;
    }
    if (values['write-demo'] !== undefined) {
      print({ written: writeDemoFiles(values['write-demo'], seed), seed, scope: AB_SCOPE });
      return 0;
    }
    if (values.compile !== undefined) {
      const version = required(values.version, 'version');
      if (!(PROMPT_VERSIONS as readonly string[]).includes(version)) {
        throw new ValidationError(`--version must be one of ${PROMPT_VERSIONS.join(', ')}`);
      }
      const rows = parseJsonlStrict(readTextFile(values.compile, 'specs'), 'specs');
      const batch = compileBatch(
        rows.map((r) => r.value),
        version as PromptVersion,
        { maxTokens: integerOption(values['max-tokens'], 'max-tokens', 75), baseSeed: integerOption(values['base-seed'], 'base-seed', 0) },
      );
      if (values.out !== undefined) {
        writeJsonlNoOverwrite(values.out, batch.prompts);
        print({ written: values.out, version: batch.version, prompts: batch.prompts.length, digest: batch.digest, specs_with_dropped_parts: batch.specs_with_dropped_parts });
      } else {
        print(batch);
      }
      return 0;
    }
    if (values.clean !== undefined) {
      const variants = required(values.variants, 'variants').split(',').map((v) => v.trim());
      const report = cleanFeedbackFile(values.clean, {
        variants,
        maxRejectRatio: numberOption(values['max-reject-ratio'], 'max-reject-ratio', 0.2),
      });
      if (values.out !== undefined) {
        writeCleanedFeedback(values.out, report.events);
      }
      const { events, ...summary } = report;
      print({ ...summary, written: values.out ?? null, kept_events: events.length });
      return 0;
    }
    if (values.ab !== undefined) {
      const control = required(values.control, 'control');
      const treatment = required(values.treatment, 'treatment');
      const report = cleanFeedbackFile(values.ab, { variants: [control, treatment] });
      const result = analyzeFeedback(report.events, {
        control,
        treatment,
        seed,
        minUsersPerArm: integerOption(values['min-users'], 'min-users', 30),
        minEffect: numberOption(values['min-effect'], 'min-effect', 0),
      });
      const { events, rejected, ...cleaning } = report;
      print({ cleaning: { ...cleaning, rejected_lines: rejected.length, kept_events: events.length }, result });
      return result.verdict === 'insufficient_data' || result.verdict === 'invalid_assignment' ? 3 : 0;
    }
    const control = required(values.control, 'control');
    const treatment = required(values.treatment, 'treatment');
    const specs = loadSpecs(values.fidelity as string);
    const annotations = parseJsonlStrict(readTextFile(required(values.annotations, 'annotations'), 'annotations'), 'annotations').map((row) => {
      try {
        return validateAnnotation(row.value);
      } catch (error) {
        throw new ValidationError(`annotations line ${row.line}: ${error instanceof Error ? error.message : String(error)}`);
      }
    });
    const results = scoreAll(specs, annotations);
    const paired = compareFidelityPaired(results, {
      control,
      treatment,
      seed,
      minSpecs: integerOption(values['min-specs'], 'min-specs', 30),
      minEffect: numberOption(values['min-effect'], 'min-effect', 0),
    });
    print({ summary: summarizeFidelity(results), paired, scope: AB_SCOPE });
    return paired.verdict === 'insufficient_data' ? 3 : 0;
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    process.stderr.write(`error: ${message}\n`);
    return 2;
  }
}

if (require.main === module) {
  process.exitCode = main(process.argv.slice(2));
}
