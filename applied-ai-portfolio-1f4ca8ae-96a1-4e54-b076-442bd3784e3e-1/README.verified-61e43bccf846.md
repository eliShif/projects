# applied-ai-portfolio (image-prompt and A/B run-evidence extension)

Image-generation prompts, feedback-driven A/B decisions and request-trace health checks need explicit, testable contracts. Free-form prompts can silently exceed a token budget or carry unsafe characters. Feedback files contain duplicates and conflicting events. A/B verdicts are unreliable when assignment is imbalanced or samples are small. Trace-window health checks need graded, named findings rather than a single pass/fail. This component addresses these offline, in a TypeScript package.

## What it does

Offline TypeScript lab (ts/) for image-generation prompts and experiment health. It has a strict image-spec contract with a deterministic, token-budgeted prompt compiler, offline A/B analysis with sample-ratio and small-sample guards, and a windowed trace watch with latency, rate and PSI/KS drift rules. A dedicated test:lab:existing entry point runs the imageprompt and abtest suites, which passed 24/24. The build and the seed-17 self-check (11/11 checks on seeded synthetic traces) also exited 0. No image model, live traffic or calibrated thresholds are involved.

1) Define a strict image-spec contract and compile it into versioned prompts with a token budget, a recorded drop order, refusal when mandatory parts do not fit, and deterministic per-spec seeds. 2) Analyze A/B feedback offline with stable hash assignment, a sample-ratio check, a user-clustered bootstrap and a decision rule that withholds a verdict on untrustworthy data. 3) Replay request traces in windows against a baseline, with latency percentiles, Wilson-bounded rate rules, PSI/KS drift and graded warn/alert findings with named failure modes. 4) Add one dedicated npm entry point, test:lab:existing, that builds the package and runs the existing imageprompt and abtest suites. The design scope is synthetic or recorded files; no live traffic, image model or production deployment is in scope.

## Solution and technologies

Single TypeScript package in ts/ (strict compiler settings, node:test). ts/src/imageprompt.ts validates an ImageSpec (unknown keys, unsafe characters, count range, forbidden/required conflicts, aspect ratio) and compiles three versioned templates. When over budget it drops the highest-rank optional part first and records it in `dropped`, and it fails rather than truncating when only mandatory parts remain. Each prompt has a derived seed and SHA-256 digest, and compileBatch rejects empty batches, duplicate ids and invalid specs, and returns a stable batch digest. ts/src/abtest.ts provides hash-based variant assignment, a chi-square sample-ratio check, a paired bootstrap, a user-clustered bootstrap for rate differences and analyzeFeedback, which returns ship_treatment, keep_control or inconclusive, or invalid_assignment / insufficient_data when the data cannot be trusted. ts/src/tracewatch.ts validates flat trace records and JSONL, and watches windows against a baseline: p50/p95/p99 latency, error, hallucination-proxy and format-violation rates with Wilson bounds, and PSI and KS drift on output_tokens and score. Findings are graded warn/alert with named failure modes. ts/src/watchcli.ts exposes a seeded self-check. The additive ts/package.json key test:lab:existing runs tsc and then node --test on dist/test/imageprompt.test.js and dist/test/abtest.test.js; existing script values, sources and tests are unchanged and no behaviour code was added. test:lab:existing is a subset of test:lab, so it adds a run path and no new tests.

TypeScript · Node.js · node:test · JSONL · Wilson interval · bootstrap A/B analysis · PSI · Kolmogorov-Smirnov

## Quick start

```sh
npm --prefix ts install
node ts/dist/src/watchcli.js --selfcheck --seed 17
```

## Results

Latest worker validation on the host:
- Install: `npm --prefix ts install` completed (exit code not recorded).
- Tests: `npm --prefix ts run test:lab:existing` exited 0. The TAP output shows 24 tests, 24 passed, 0 failed, 0 skipped (13 abtest, 11 imageprompt). This covers prompt determinism, token-budget drop order, mandatory-part refusal, batch digest stability and rejections, assignment balance, sample-ratio check, bootstrap exactness and reproducibility, verdict rules and both trust guards. It is software verification on test-helper-generated inputs, not a measured quality result.
- Build: `npm --prefix ts run build` exited 0.
- Smoke: `node ts/dist/src/watchcli.js --selfcheck --seed 17` exited 0 with all_passed true and 11 of 11 checks. On seeded synthetic traces the control scenario gave verdict ok. Six injected single-shift faults (latency regression, hallucination-proxy surge, error surge, format surge, output-token drift, score drift) each gave verdict alert with the matching failure mode, first warn and first alert in window 0. A rerun was identical, the file round trip was identical, a tiny window gave insufficient_data and a duplicate request id was rejected.
These outcomes show the machinery behaves as designed on synthetic inputs. They are not detection rates, accuracy or image-quality measurements. The earlier authoring session could not run commands, so it claimed no counts; the figures above come from the later worker run.

## Scope and limitations

No image model is called and no image fidelity is measured; the image side is a deterministic prompt compiler. There is no scale evidence.

The token count is an estimate, not a model tokenizer; templates, ranks and the default budget are design choices.

A/B analysis and trace watching use seeded synthetic data and self-written JSONL files. There is no live traffic, no feedback loop and no deployment. Decision and alert thresholds are uncalibrated defaults.

The hallucination figure is a flag-based proxy, not a measured hallucination rate. Injected faults are single fixed-size shifts, so detecting them is not a detection-rate estimate.

The tracewatch and watchcli unit suites were not run in this validation. Only seed 17 was run, and the Node.js version was not recorded.

test:lab:existing overlaps with test:lab, so it adds a run path and no new tests.

No Python parity evidence exists for this component, and no observability or tracing tool is used.

The SQLite queue-load reports in results/ are unrelated to this component and were not used as evidence.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
