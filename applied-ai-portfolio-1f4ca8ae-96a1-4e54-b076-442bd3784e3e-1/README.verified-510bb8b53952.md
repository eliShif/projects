# applied-ai-portfolio: TypeScript LLM-ops monitor with Python parity

LLM-powered services can silently degrade in latency, output format, citation validity, grounding, abstention behaviour or input distribution. Catching that needs windowed monitoring against a reference period, strict handling of recorded traces, and a second implementation that can be shown to agree with a reference on the same inputs. This component is a TypeScript monitor for those checks. It runs offline on synthetic or recorded span-style traces and is compared with the existing Python module.

## What it does

An offline TypeScript package for monitoring LLM request streams. It strictly loads span-style JSONL traces and computes windowed p50/p95/p99 latency, Wilson-interval hallucination-proxy rates and PSI/KS drift. It has a replay CLI with defined exit codes, a finite self-check and a trace fixture writer. Parity tests replay shared trace files through the TypeScript code and the unmodified Python reference. The build, the discovery run (183 tests) and the seed-17 self-check all exited 0. The self-check raised no alert on the control and an alert for all 8 injected faults in every window. Scope is synthetic data, uncalibrated thresholds and no live monitoring.

1) Load span-style JSONL traces (an llm.request root with an llm.generate child) with strict, line-numbered validation and convert them to request records.
2) Monitor records in time windows against a reference period. Compute p50/p95/p99 latency, invalid-citation, ungrounded, format-failure and two-sided abstention rates (the proxy rates use a Wilson-interval rule), and PSI/KS drift on input length, output length and retrieval score.
3) Provide a CLI with a finite self-check, a fixture writer that will not overwrite, and a trace replay with exit codes 0/3/2/1.
4) Check the TypeScript implementation against the unmodified Python reference on shared trace files.
5) Keep the build, test and smoke path reproducible from declared commands.

## Solution and technologies

The package is self-contained in ts/ (npm, strict tsc, node:test). Modules:
- ts/src/stats.ts: linear percentile, Wilson interval, PSI with reference-quantile bins and constant-reference handling, KS distance and critical value.
- ts/src/traces.ts: span and record validation, line-numbered JSONL parsing, duplicate and orphan span detection, no-overwrite export with non-finite rejection, and span/record conversion.
- ts/src/monitor.ts: configuration validation, window bucketing, latency ratio alerts, Wilson rate alerts, PSI/KS drift alerts and insufficient_data windows.
- ts/src/synthetic.ts: a seeded generator (SHA-256 seed mixing, mulberry32, Box-Muller), the control scenario plus 8 fault scenarios, and the self-check.
- ts/src/replay.ts and ts/src/cli.ts: replay of a trace file and the command line (--selfcheck, --write-fixture, --replay).
Data flow: synthetic records or a loaded trace file → recordsFromSpans → monitor → windows and alerts → replay result.
Verification: node:test suites (stats, traces, monitor, cli, parity). The parity suite writes a trace file, replays it through the TypeScript code and through `python -m portfolio.llm_quality_ops --replay`, and compares status, window count, alert kinds and each alert's window, metric, direction, observed value and threshold. Numbers are compared at relative tolerance 1e-9. tests/test_llmops_typescript.py runs the TypeScript suite from the Python discovery command. The Python module is the reference and is unchanged.

TypeScript · Node.js · node:test · npm · Python · NumPy · unittest · JSONL span-style tracing · PSI/KS drift detection · Wilson interval

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install --no-cache-dir 'torch>=2.9,<3' --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install --no-cache-dir -r requirements.txt
npm --prefix ts install --no-audit --no-fund
node ts/dist/src/cli.js --selfcheck --seed 17
```

## Results

Executed on the worker host (Python 3.14, CPU torch 2.15.0+cpu; the Node version was not recorded in the supplied output):
- `npm --prefix ts run build` (tsc) exited 0.
- The full Python discovery command exited 0: 183 tests ran in 186.519 s, OK. Two of them are the TypeScript component tests, test_sources_and_manifest_are_present and test_typescript_suite_passes. The TypeScript node:test suites (including parity) ran only through the nested test, and its output shows pass/fail only.
- `node ts/dist/src/cli.js --selfcheck --seed 17` exited 0 with all_passed true. It used 600 reference and 600 current synthetic records and 3 windows per scenario.
  - The same-distribution control had status ok and no alerts.
  - Latency spike: p95 and p99 alerts in all 3 windows.
  - Invalid-citation surge, ungrounded surge, format failures and abstention surge: the expected proxy alert in every window.
  - Abstention collapse: alerts with direction down in every window.
  - Input-length drift and retrieval-score drift: PSI and KS alerts in every window.
  - The exported trace file reloaded to identical records (trace_roundtrip_identical true).
Scope of these outcomes: they show the detectors fire on the designed single fixed-size shifts in one seeded synthetic run. They are not detection rates, delay estimates, real-traffic results or quality evidence for any prompt or model. No latency or throughput measurement of the TypeScript code was made. Unrelated earlier results in this repository, including the SQLite queue load reports, stay in their own unchanged reports and are not part of this card.

## Scope and limitations

All data are synthetic. The TypeScript generator is its own seeded PRNG and does not reproduce the NumPy streams, so parity is established on shared trace files, only for the listed scenarios and seeds, with a relative tolerance of 1e-9 on observed and threshold values.

Monitoring is offline replay. It is not live monitoring and not a production deployment. Alert thresholds (ratio 1.5, margin 0.05, PSI 0.25, KS alpha 1e-4) are uncalibrated defaults shared with the Python module.

Fault scenarios are single fixed-size shifts, so they do not estimate real detection rates or delay. A different seed could in principle give a KS false alarm on the control.

Hallucination figures are proxies (citation ids absent from the passages, answers absent from the cited text, abstention and format rates). They do not detect fluent wrong claims that cite valid passages.

Tracing is self-built and span-style. It is not OpenTelemetry and uses no observability product.

JSON.parse rejects NaN and Infinity literals that Python's json.loads accepts, so the TypeScript loader is stricter for those inputs.

The TypeScript suite ran only through the nested Python test, which shows pass/fail only. No standalone `npm --prefix ts test` output was supplied, and the Node.js version was not recorded.

Parity depends on the Python reference having the same logic. Hand-computed values in the statistics tests are the independent check.

The Python real-model --model-dir path is not exercised. The component does not cover prompt comparison or image-generation prompting, and it has no prompt A/B or deployment evidence.

The nested Python+TypeScript run lengthens the discovery command, and the Python parity tests need the repository virtualenv.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
