/**
 * JSONL helpers for the prompt lab: strict parsing (first error aborts, with the line number), lenient parsing
 * (errors are returned per line) and a no-overwrite writer.
 */
import * as fs from 'node:fs';
import * as path from 'node:path';

import { ValidationError } from './stats';

export interface JsonLine {
  line: number;
  value: unknown;
}

export interface JsonLineError {
  line: number;
  error: string;
}

/** Parses every non-blank line; invalid JSON is reported per line instead of aborting. */
export function parseJsonlLenient(text: string): { rows: JsonLine[]; errors: JsonLineError[]; nonBlank: number } {
  const rows: JsonLine[] = [];
  const errors: JsonLineError[] = [];
  let nonBlank = 0;
  text.split(/\r?\n/).forEach((raw, index) => {
    if (raw.trim() === '') {
      return;
    }
    nonBlank += 1;
    try {
      rows.push({ line: index + 1, value: JSON.parse(raw) as unknown });
    } catch {
      errors.push({ line: index + 1, error: 'invalid_json' });
    }
  });
  return { rows, errors, nonBlank };
}

/** Parses every non-blank line and throws a ValidationError naming the first bad line; empty input is an error. */
export function parseJsonlStrict(text: string, label: string): JsonLine[] {
  const { rows, errors, nonBlank } = parseJsonlLenient(text);
  if (errors.length > 0) {
    throw new ValidationError(`${label}: line ${errors[0].line} is not valid JSON`);
  }
  if (nonBlank === 0) {
    throw new ValidationError(`${label}: no records found`);
  }
  return rows;
}

export function readTextFile(file: string, label: string): string {
  try {
    return fs.readFileSync(file, 'utf8');
  } catch {
    throw new ValidationError(`${label}: cannot read '${file}'`);
  }
}

/** Writes one JSON object per line; refuses to overwrite an existing file. */
export function writeJsonlNoOverwrite(file: string, rows: readonly unknown[]): number {
  fs.mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
  try {
    fs.writeFileSync(file, rows.map((row) => `${JSON.stringify(row)}\n`).join(''), { encoding: 'utf8', flag: 'wx' });
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'EEXIST') {
      throw new ValidationError(`refusing to overwrite existing file '${file}'`);
    }
    throw error;
  }
  return rows.length;
}
