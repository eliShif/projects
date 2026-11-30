# applied-ai-portfolio

LLM-backed services can degrade in ways that are easy to miss: tail latency creeps up, error or format-violation rates rise, ungrounded or invalid-citation outputs increase, and output length or score distributions drift. A single alert threshold gives no early warning, no name for the failure mode, and no way to separate "not enough data" from "healthy". This component provides an offline trace-window watch. It reads flat per-request trace records, compares time windows with a baseline period, and returns graded, explainable health verdicts.

## What it does

Offline trace-window watch for LLM request traces, written in strict TypeScript as an additive component of the ts/ package. It validates flat request records (unknown keys, non-finite numbers and duplicate request IDs are rejected) and compares time windows with a baseline period. It reports latency p50/p95/p99, error, hallucination-proxy and format-violation rates with Wilson intervals, and PSI/KS drift of output length and score. Two severities per rule give warn and alert findings with named failure modes, per-window and overall verdicts (ok, warn, alert, insufficient_data), and the first warn and first alert windows. A CLI maps verdicts to exit codes, writes demo data without overwriting files, and runs an 11-check self-check. Worker validation passed: install, tests, build and the seed-17 self-check all exited 0. On seeded synthetic traces, the control raised no alert and each of six injected faults raised an alert naming its failure mode. Scope is offline replay with a flag-based hallucination proxy and uncalibrated thresholds. It is not live monitoring, and no detection rates were measured.

1) Define a strict flat request-record contract (request_id, ts_ms, latency_ms, ok, ungrounded, optional invalid_citation, format_violation, output_tokens, score) that rejects unknown keys, wrong types, non-finite numbers and duplicate request_id values, with line numbers for JSONL files.
2) Per window, compute latency p50/p95/p99, error, hallucination-proxy and format-violation rates with Wilson intervals, and PSI/KS drift of output_tokens and score against the baseline.
3) Emit warn and alert findings, each with a named failure mode, and give a verdict per window and for the whole run (ok, warn, alert, insufficient_data). Report the first window that warns and the first that alerts.
4) Provide a CLI with verdict-mapped exit codes, a seeded synthetic generator with six injected faults, a no-overwrite demo writer, and a finite self-check.
5) Extend the existing strict-TypeScript ts/ package without changing the earlier monitor module.

## Solution and technologies

New modules in the ts/ package:
- ts/src/tracewatch.ts holds the record validators (validateWatchRecord, validateWatchRecords, parseWatchJsonl), the validated configuration, and watch(). watch() buckets records by ts_ms into windows. It applies a strict-inequality latency rule (warn above 1.25x baseline p95, alert above 1.5x). It applies rate rules (warn when the window rate exceeds the baseline rate plus 0.05, alert when the lower Wilson bound exceeds it) and PSI/KS drift rules at two levels each (PSI 0.1/0.25, KS alpha 0.01/0.0001). A window with fewer than 30 records, or a baseline with fewer than 100, gives insufficient_data and no findings. The hallucination proxy counts a record once if it carries ungrounded or invalid_citation.
- ts/src/watchsynthetic.ts has the seeded generator (six single-shift faults plus a control), the no-overwrite demo writer, and the 11-check self-check.
- ts/src/watchcli.ts has the self-check, demo-writing and replay modes. Exit codes: 0 ok, 4 warn, 3 alert, 5 insufficient_data, 2 invalid input, 1 failed self-check.
The modules reuse the percentile, Wilson, PSI and KS helpers, the JSONL parser and writer, and the seeded RNG already in the package. Data flow: JSONL text -> line-numbered parser -> watch(baseline, current, config) -> window metrics, drift and findings -> per-window and overall verdicts, failure modes, first warn/alert window -> CLI exit code.
Run commands: npm --prefix ts install; npm --prefix ts run build; npm --prefix ts run test:lab; node ts/dist/src/watchcli.js --selfcheck --seed 17.

Node.js · node:test · JSONL · PSI and two-sample KS drift detection · Wilson interval · latency percentiles · seeded synthetic data generation

## Quick start

```sh
npm --prefix ts install
node ts/dist/src/watchcli.js --selfcheck --seed 17
```

## Results

Worker validation, run after the authoring session: npm install, the test:lab script, the TypeScript build and the documented self-check command all exited 0.
Self-check, seed 17 only, seeded synthetic traces (all_passed true, 11 of 11 checks). Each scenario is compared with its baseline period.
- Control (same distribution): verdict ok, no failure modes, no first warn or alert window.
- Six single fixed-size shifts: verdict alert in each case, with the failure mode matching the injected fault. latency_regression, hallucination_proxy_surge, error_surge, format_violation_surge, output_tokens_drift and score_drift were each named for their own fault.
- In every fault scenario the first warn window and the first alert window were both window 0. Early warning before an alert is therefore not shown by the synthetic scenarios. It is shown only on a separate hand-built test stream.
- Further checks passed: an identical rerun, a lossless file round trip, insufficient_data for a tiny window, and rejection of a duplicate request_id.
Hand-computed expectations asserted in the tests: percentiles 30/48/49.6; Wilson upper bound about 0.0876 after zero flags; PSI 0 and KS 0 for identical distributions; KS 0.5 on {1,2,3,4} vs {3,4,5,6}; KS distance 0.99 against a critical value near 0.416; the exact strict boundary at 1.25x baseline p95.
No detection rate, detection delay, false-alarm rate or measurement on real traffic was produced.

## Scope and limitations

Offline replay over recorded or synthetic files only. No live system, live traffic, deployment or alerting channel is involved, so this is not production monitoring.

The hallucination figure is a proxy from recorded flags (ungrounded, invalid_citation). It is not a measured hallucination rate, and how the flags are produced is outside this component.

All thresholds are uncalibrated defaults: latency ratios 1.25 and 1.5, rate margin 0.05, PSI 0.1 and 0.25, KS alphas 0.01 and 0.0001, and minimums of 30 records per window and 100 per baseline. The warn level has a nonzero false-alarm rate by construction, so the control check asserts no alert, not no warning. No many-seed false-alarm rate was measured.

Synthetic scenarios are single fixed-size shifts from a small seeded generator. Detecting them validates the rules and the pipeline, not real detection rates or delay. Only seed 17 was run, and in every fault scenario the first warn window equals the first alert window.

Windows are evaluated independently, with no correction for repeated looks. The baseline is assumed representative. Drift features are limited to output_tokens and score. Out-of-order data is handled only by sorting on ts_ms.

No observability product, tracing standard or span model is used. There is no Python counterpart or parity run for this module. The earlier monitor and parity suites and the Python wrapper test were not part of this validation. The Node.js version was not recorded.

The supplied docs/application-54a5d041.md entry was truncated (complete=false), so no patch is proposed for it. Its appended trace-window section may still contain pre-validation wording and needs a separate update when the full file is available.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
