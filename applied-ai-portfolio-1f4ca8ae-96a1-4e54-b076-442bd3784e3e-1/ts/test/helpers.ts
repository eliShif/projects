import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { spawnSync } from 'node:child_process';

import { RequestRecord } from '../src/traces';
import { StreamParams, syntheticRecords } from '../src/synthetic';

/** Repository root: this file compiles to <root>/ts/dist/test/helpers.js. */
export const REPO_ROOT = path.resolve(__dirname, '..', '..', '..');
export const CLI_PATH = path.resolve(__dirname, '..', 'src', 'cli.js');

export function tempDir(prefix = 'llmops-ts-test-'): string {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

export function removeDir(directory: string): void {
  fs.rmSync(directory, { recursive: true, force: true });
}

export function runCli(args: string[]): { status: number | null; stdout: string; stderr: string } {
  const done = spawnSync(process.execPath, [CLI_PATH, ...args], { encoding: 'utf8' });
  return { status: done.status, stdout: done.stdout, stderr: done.stderr };
}

/** Python executable used for parity checks (LLMOPS_PYTHON overrides the repository virtualenv). */
export function pythonPath(): string {
  return process.env.LLMOPS_PYTHON ?? path.join(REPO_ROOT, '.venv', 'bin', 'python');
}

export function parityEnabled(): boolean {
  return process.env.LLMOPS_SKIP_PARITY !== '1';
}

/**
 * Stream of `segments` consecutive 200-record windows (one per override set) so that a fault can be placed
 * in a chosen window only. The reference stream is 600 records of the default distribution.
 */
export function segmentedStream(
  seed: number,
  segments: Partial<StreamParams>[],
): { reference: RequestRecord[]; current: RequestRecord[] } {
  const reference = syntheticRecords(seed, 600);
  const current: RequestRecord[] = [];
  segments.forEach((overrides, i) => {
    current.push(...syntheticRecords(seed + 100 + i, 200, overrides, 60000 + i * 20000));
  });
  return { reference, current };
}
