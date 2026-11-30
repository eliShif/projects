// Bundles tests/*.test.ts and runs them with the built-in node:test runner.
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { bundle, root } from "./bundle.mjs";

const testsDir = join(root, "tests");
const entries = readdirSync(testsDir)
  .filter((f) => f.endsWith(".test.ts"))
  .map((f) => join(testsDir, f));

if (entries.length === 0) {
  console.error("no tests found in tests/");
  process.exit(1);
}

const out = await bundle(entries, "tests");
const files = readdirSync(out)
  .filter((f) => f.endsWith(".mjs"))
  .map((f) => join(out, f));
const res = spawnSync(process.execPath, ["--test", ...files], { stdio: "inherit" });
process.exit(res.status ?? 1);
