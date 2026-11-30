# applied-ai-portfolio

Teams running LLM-backed services need an early, graded signal when recent request traffic departs from a healthy baseline: latency regressions, rising error, ungrounded-answer or format-violation rates, and shifts in output length or score distributions. Naive point-estimate alerts fire on small windows and give no failure mode. This component provides an offline, deterministic way to replay recorded or synthetic request traces and obtain warn/alert verdicts with named failure modes.

## What it does

Offline TypeScript trace-window watch for recorded or synthetic LLM request traces. It reports latency p50/p95/p99, error, hallucination-proxy (flag-based) and format-violation rates with Wilson bounds, and PSI/KS drift. It gives graded warn/alert verdicts with named failure modes, and a strict JSONL record contract. The CLI has defined exit codes, a no-overwrite demo writer and a seeded self-check. Worker validation passed: test:lab:extension 28/28, build exit 0, self-check 11/11 on seed 17 synthetic data. Thresholds are uncalibrated, and it is not live monitoring.

1) Define a strict flat request-record contract (request_id, ts_ms, latency_ms, ok, ungrounded, optional invalid_citation, format_violation, output_tokens, score) that rejects unknown keys, wrong types, non-finite numbers and duplicate request_id values with line numbers. 2) Compute per-window latency p50/p95/p99 and error, hallucination-proxy and format-violation rates with Wilson bounds, plus PSI and KS drift of output_tokens and score against a baseline period. 3) Grade each rule at warn and alert levels, name the failure mode, report per-window and overall verdicts and the first warning and first alert windows, and return insufficient_data for small windows. 4) Provide a finite CLI with defined exit codes, a no-overwrite demo writer and a seeded self-check. 5) Keep the existing image-prompt lab test script unchanged and run the new suites under a separate script.

## Solution and technologies

Strict-mode TypeScript in ts/ (Node.js with node:test, npm). ts/src/tracewatch.ts holds the record contract (validateWatchRecord, parseWatchJsonl), the configuration (makeWatchConfig, validateWatchConfig) and watch(baseline, current, config): window bucketing by ts_ms, a latency-ratio rule (warn above 1.25x and alert above 1.5x of baseline p95), rate rules (warn on a raised point estimate, alert when the Wilson lower bound clears baseline rate plus 0.05), PSI (0.1/0.25) and KS (alpha 0.01/0.0001) drift rules, and per-window and overall verdicts. ts/src/watchsynthetic.ts generates seeded synthetic traces, six single-shift fault scenarios and the 11-check self-check. ts/src/watchcli.ts provides --selfcheck, --write-demo and baseline/current replay; exit codes are 0 ok, 4 warn, 3 alert, 5 insufficient data, 2 invalid input and 1 failed self-check. Shared helpers come from the existing stats.ts, jsonl.ts, rng.ts and traces.ts modules. Data flow: JSONL text, then line-numbered parsing, then watch(), then findings and verdicts, then a printed report and exit code. package.json scripts: test:lab (original image-prompt lab suites), test:lab:extension (tracewatch and watchcli suites), smoke:watch.

TypeScript · Node.js · node:test · npm · JSONL · Wilson interval · PSI · Kolmogorov-Smirnov · bootstrap A/B analysis

## Quick start

```sh
npm --prefix ts install
node ts/dist/src/watchcli.js --selfcheck --seed 17
```

## Results

Worker validation after the repair (npm install completed): (1) npm --prefix ts run test:lab:extension exited 0 with 28 tests run, 28 passed, 0 failed, 0 skipped. These are 21 tracewatch tests and 7 watchcli tests that spawn the compiled CLI. (2) npm --prefix ts run build exited 0. (3) node ts/dist/src/watchcli.js --selfcheck --seed 17 exited 0 with all_passed true and 11 of 11 checks. Self-check outcome on seeded synthetic streams: the control scenario gave verdict ok with no failure modes. Six fault scenarios each gave verdict alert with one named failure mode: latency_regression, hallucination_proxy_surge, error_surge, format_violation_surge, output_tokens_drift and score_drift. In every faulted scenario first_warn_window and first_alert_window were both 0, so the self-check does not demonstrate warning-before-alert lead time. That ordering is covered only by a unit test on constructed windows. The other checks were an identical rerun, a lossless file round trip, insufficient_data for a tiny window and rejection of a duplicate request_id. Method and scope: seeded synthetic traces from this repository (seed 17 only), single fixed-size fault shifts, uncalibrated default thresholds, offline replay. These outcomes verify the pipeline and do not estimate detection rate, false-alarm rate, detection delay or quality on real traffic. The recorded SQLite queue load reports in results/store_load and results/store_load_verified belong to a different component. They remain unchanged in their own reports and are not part of this card.

## Scope and limitations

Offline replay over recorded or synthetic traces only; no live system, live traffic, deployment or alerting channel.

The hallucination figure is a proxy computed from recorded ungrounded or invalid-citation flags, not a measured hallucination rate.

All thresholds are uncalibrated defaults. Synthetic faults are single fixed-size shifts. The self-check was run and designed for seed 17 only, so detection rates, false-alarm rates and detection delay are not estimated.

The self-check scenarios all alert in window 0 with first-warn equal to first-alert; warning-before-alert ordering is verified only by a unit test on constructed windows.

No Python counterpart or parity run exists for this module. Node.js version was not recorded.

npm run test:lab (original image-prompt lab suites) was not run in this validation, and byte-identical restoration of its package.json value cannot be confirmed from the supplied data. It was reported by the builder and needs a preservation check.

docs/application-54a5d041.md was supplied truncated (complete=false), so its earlier statement that test:lab lists two extra test files was not patched here. The builder's appended correction section could not be verified from the supplied text. DOCUMENTATION.md and VALIDATION.md were not supplied.

No image model is called (R01 remains a gap for Flux and Imagen), there is no live A/B traffic (R03), no production deployment (R06), and no observability or tracing tool is used (R13).

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
