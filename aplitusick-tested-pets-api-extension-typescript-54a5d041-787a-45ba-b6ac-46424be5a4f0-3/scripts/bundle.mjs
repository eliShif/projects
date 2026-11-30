// Shared helper: bundle TypeScript entry points with the esbuild that is already a
// devDependency of this project, so tests/smoke run without extra tooling.
import { build } from "esbuild";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const outDir = join(root, "node_modules", ".cache", "pets-build");

export async function bundle(entryPoints, subdir) {
  const target = join(outDir, subdir);
  rmSync(target, { recursive: true, force: true });
  mkdirSync(target, { recursive: true });
  await build({
    entryPoints,
    outdir: target,
    bundle: true,
    platform: "node",
    format: "esm",
    target: "node20",
    outExtension: { ".js": ".mjs" },
    logLevel: "warning",
  });
  // Fail early with a clear message if a named entry did not produce <name>.mjs.
  if (!Array.isArray(entryPoints)) {
    for (const name of Object.keys(entryPoints)) {
      if (!existsSync(join(target, `${name}.mjs`))) {
        throw new Error(`bundle: expected output ${name}.mjs was not produced in ${target}`);
      }
    }
  }
  return target;
}
