# applied-ai-portfolio

Teams running LLM or AI services need to tell, from recorded request traces, whether a recent window of traffic has degraded against a baseline period. Latency tails, error and format-violation rates, flag-based hallucination proxies and output or score distributions can each shift independently. Small windows give noisy rates, so a naive threshold either misses real regressions or raises false alarms. This component of the applied-ai-portfolio TypeScript lab (the trace-window watch) provides an offline, reproducible way to grade those windows and name the failure mode.

## What it does

Offline TypeScript trace-window watch in the applied-ai-portfolio lab. It replays recorded or synthetic LLM request traces against a baseline window and reports latency p50/p95/p99, Wilson-bounded error, hallucination-proxy and format-violation rates, and PSI/KS drift, with warn/alert findings and named failure modes. It gives insufficient_data for small windows and exposes a CLI with defined exit codes. Worker validation passed: build exit 0, 28/28 tests, and a seed-17 self-check with 11/11 checks (control ok, six planted faults each alerting with its expected failure mode). Scope is offline and synthetic, with uncalibrated thresholds and a flag-based hallucination proxy.

1) Define a strict flat request-record contract (request_id, ts_ms, latency_ms, ok, ungrounded, optional invalid_citation, format_violation, output_tokens, score) with line-numbered JSONL errors and duplicate-id rejection. 2) Compute per-window latency p50/p95/p99, error, hallucination-proxy and format-violation rates with Wilson bounds, and PSI/KS drift against a baseline window. 3) Give graded warn/alert findings with named failure modes, a verdict per window and overall, first-warning and first-alert windows, and an insufficient_data guard for small windows. 4) Provide a finite CLI with defined exit codes, a no-overwrite demo writer and a seeded self-check. 5) Add this as a new component without changing the earlier test:lab script or existing sources.

## Solution and technologies

Strict-mode TypeScript in ts/, run with Node.js and node:test. ts/src/tracewatch.ts holds the WatchRecord contract (validateWatchRecord, validateWatchRecords, parseWatchJsonl, loadWatchJsonl), the WatchConfig with validation, and watch(baseline, current, config): window bucketing by ts_ms, a latency-ratio rule (warn above 1.25x and alert above 1.5x the baseline p95), rate rules with Wilson bounds, PSI/KS drift rules on output_tokens and score, and per-window and overall verdicts. ts/src/watchsynthetic.ts generates seeded synthetic traces, six single-shift fault scenarios, a no-overwrite demo writer and the 11-check self-check. ts/src/watchcli.ts provides --selfcheck, --write-demo and replay with --baseline/--current. Exit codes: 0 ok, 4 warn, 3 alert, 5 insufficient data, 2 invalid input, 1 failed self-check. It reuses stats.ts (percentile, Wilson, PSI, KS), jsonl.ts and rng.ts. The new tests run under the separate npm script test:lab:extension, and smoke:watch is the same command as the self-check. test:lab is unchanged and still lists only the original five image-prompt-lab suites. Data flow: JSONL text, then parseWatchJsonl, then watch(), then a report that the CLI maps to an exit code.

TypeScript · Node.js · node:test · npm · JSONL · Wilson interval · PSI · Kolmogorov-Smirnov · bootstrap A/B analysis

## Quick start

```sh
npm --prefix ts install
node ts/dist/src/watchcli.js --selfcheck --seed 17
```

## Results

Worker validation after dependency installation: the build (tsc) exited 0. The extension test script ran the tracewatch and watchcli suites and passed 28 of 28 tests, with 0 failed, cancelled or skipped. The seed-17 self-check (node ts/dist/src/watchcli.js --selfcheck --seed 17) exited 0 with all_passed true and 11 of 11 checks passing. Self-check scenarios (synthetic seeded traces, one seed, one run):
- control_same_distribution gave verdict ok with no failure modes and no first warn or alert window.
- latency_regression, hallucination_surge, error_surge, format_surge, output_drift and score_drift each gave alert with exactly one named failure mode: latency_regression, hallucination_proxy_surge, error_surge, format_violation_surge, output_tokens_drift and score_drift respectively.
- first_warn_window and first_alert_window were both 0 in every faulted scenario, so the self-check does not show a warning arriving before an alert. That ordering is covered only by a unit test on a constructed multi-window input.
Other checks passed: rerun is identical, file round trip is identical, a tiny window gives insufficient_data and a duplicate request_id is rejected.
These are software checks and one seeded synthetic self-check. The faults are single fixed-size shifts planted by the generator, so the results show the machinery detects those planted shifts. They do not estimate detection rates, detection delay or false-alarm rates on real traffic.

## Scope and limitations

Offline replay over recorded or synthetic traces only. No live system is observed, and there is no live traffic, deployment or alerting channel.

The hallucination figure is a proxy built from recorded flags (ungrounded or invalid citation), not a measured hallucination rate.

All thresholds are uncalibrated defaults. The synthetic faults are single fixed-size shifts, the self-check was run for seed 17 only, and a different seed could change a control outcome.

In the seed-17 self-check, first_warn_window and first_alert_window were both 0 for every fault. Warning-before-alert behaviour is shown only by a unit test on constructed input, not by the self-check.

The control replay test asserts no alert, not no warning.

There is no Python counterpart or parity run for the watch module, and the Python wrapper test was not run for this change.

The original test:lab suites were not run in this validation. The earlier image-prompt compiler and A/B components are existing, unchanged code. No image model is called (R01), there is no live A/B traffic (R03) and there is no production deployment (R06).

No observability or tracing-tool familiarity is claimed (R13).

docs/application-54a5d041.md was supplied truncated, so the corrected text in its watch section and Run section was not independently reviewed. CODE_MAP.md and README.md were reviewed and state that test:lab is unchanged and that test:lab:extension and smoke:watch are the new keys. README.md keeps a short addendum repeating this correction. It is redundant but consistent.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
