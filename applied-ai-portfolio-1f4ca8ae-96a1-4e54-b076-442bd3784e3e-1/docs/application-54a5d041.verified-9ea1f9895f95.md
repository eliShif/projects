# LLM quality operations extension

This extension adds an offline toolkit for prompt-version comparison, windowed monitoring of LLM request streams, drift detection and span-style trace export. It is purely additive: `portfolio/llm_quality_ops.py` and `tests/test_llm_quality_ops.py` are new, and no existing source, test, result or documentation line was changed. The earlier test suite remains part of the documented discovery command.

## What was added

| Path | Purpose |
|---|---|
| `portfolio/llm_quality_ops.py` | Synthetic evidence cases, prompt versions, strict output parsing and grounded-correct scoring, a deterministic stub generator and an adapter for the existing local model, paired prompt comparison, windowed monitor (p50/p95/p99, proxy rates, PSI/KS drift), JSONL span export/load, synthetic request streams with injectable faults, a finite check and a CLI |
| `tests/test_llm_quality_ops.py` | Success and failure tests for each part (see below) |

Reused from the existing code: `portfolio.common.clustered_difference` (paired case-clustered bootstrap), `portfolio.common.wilson`, `portfolio.common.write_json`, `portfolio.measurement.distribution` (p50/p95), `RunRecord` (empty-output requirement, failure cleanup, manifest hashes) and `portfolio.local_lm.LocalLM` (only through the optional `--model-dir` path).

## Requirement coverage

| IDs | Behaviour | Implementation | Tests |
|---|---|---|---|
| R01 (LLM part) | Versioned prompts and strict JSON output contract (answer, citations, abstain); prompt versions compared on identical cases and seeds | `portfolio/llm_quality_ops.py` (`PROMPT_VERSIONS`, `render_messages`, `parse_output`, `score_case`, `evaluate_version`) | `tests/test_llm_quality_ops.py` (`ParsingAndScoringTests`, `PromptComparisonTests`) |
| R04 | Experiment side: paired comparisons with recorded protocol, manifest and traces. Monitoring side: replay of a recorded trace file through the monitor, with alerts | `portfolio/llm_quality_ops.py` (`run_demo`, `main`, `monitor`), `portfolio/measurement.py` (`RunRecord`) | `tests/test_llm_quality_ops.py` (`CommandLineTests`, `MonitorTests`) |
| R06 | Paired prompt-version A/B comparison on shared synthetic data with a clustered bootstrap interval and a three-way decision; identical versions and reversed order are tested | `portfolio/llm_quality_ops.py` (`compare_evaluations`, `compare_versions`), `portfolio/common.py` (`clustered_difference`) | `tests/test_llm_quality_ops.py` (`PromptComparisonTests`) |
| R07 | Windowed latency p50/p95 (existing `distribution`) and p99 (new `percentile`); alert when p95/p99 exceed the reference by a ratio; injected latency spike detected, same-distribution control quiet, localisation to the degraded window | `portfolio/llm_quality_ops.py` (`percentile`, `latency_stats`, `monitor`), `portfolio/measurement.py` (`distribution`) | `tests/test_llm_quality_ops.py` (`StatisticsTests`, `MonitorTests`) |
| R08 | Hallucination proxies per window: invalid-citation rate, ungrounded-answer rate, format-failure rate, abstention rate, using a Wilson-interval rule against the reference rate | `portfolio/llm_quality_ops.py` (`score_case`, `monitor`), `portfolio/common.py` (`wilson`) | `tests/test_llm_quality_ops.py` (`ParsingAndScoringTests`, `MonitorTests`) |
| R09 | PSI and KS drift on input length, output length and retrieval score against a reference window, with thresholds, a no-alert control and unshifted-feature check; windows with too little data never alert | `portfolio/llm_quality_ops.py` (`psi`, `ks_statistic`, `ks_critical`, `monitor`) | `tests/test_llm_quality_ops.py` (`StatisticsTests` incl. SciPy cross-check of KS, `MonitorTests`) |
| R19 | Span-style JSONL trace export (`trace_id`, `span_id`, parent, start, duration, token counts, scoring attributes), strict loading with line-numbered errors, replay through the monitor | `portfolio/llm_quality_ops.py` (`request_spans`, `export_traces_jsonl`, `load_traces_jsonl`, `validate_spans`) | `tests/test_llm_quality_ops.py` (`TraceTests`, `CommandLineTests`) |

## Behaviour that is tested to fail

Unknown prompt versions, empty seeds or cases, fewer than two cases for the bootstrap, unpaired evaluations, malformed generator output (non-string text, negative or NaN seconds, missing fields), malformed model output (not JSON, wrong schema, abstain/answer mismatch), invalid monitor records, too-small reference, empty current stream, invalid configuration, trace files with bad JSON, orphan spans, duplicate ids or bad status, refusal to overwrite an existing trace file or run directory, and CLI exit codes (0 healthy, 3 alert on replay, 2 invalid input, 1 failed check).

## Run

See the README section "LLM quality operations extension" for the exact setup and commands. The finite check is `.venv/bin/python -m portfolio.llm_quality_ops --seed 17`; it prints its own computed values and no result files are shipped.

## Limitations

- All data are synthetic. The default generator is a rule-based stub, not a language model. With it the comparison results verify the framework (pairing, scoring, bootstrap, decisions), not the quality of any prompt; its latency is simulated from token counts.
- Prompt-version differences found on 24 synthetic cases and 3 repeats are not evidence about real prompts. No image-generation prompting is involved; the extension covers LLM text prompts only.
- Monitoring is offline replay over synthetic or recorded traces. It is not live monitoring, has no connection to any serving system and makes no production-scale claim. The windows use a logical clock in the evaluation traces.
- Hallucination figures are proxies: ids not present in the supplied passages, answers absent from the cited text, and abstention rate. They do not detect fluent but wrong claims that cite valid passages.
- Alert thresholds (ratio 1.5, margin 0.05, PSI 0.25, KS alpha 1e-4) are defaults chosen for the synthetic streams; they have not been calibrated against real traffic. Fault scenarios are single injected shifts of fixed size, so detection of them does not estimate real-world detection rates or delay.
- The `--model-dir` path (real local model) was not exercised by this extension's tests, which use a fake object with the same interface.
- Trace export follows a span-style layout but is not an OpenTelemetry exporter and no observability product is used.
- Existing portfolio limitations (single-seed model integrations, SQLite prototype scope, no production deployment evidence) are unchanged.

## TypeScript monitor with Python parity (appended section)

This section was appended later. The text above is unchanged, and the Python module and its tests are not modified.

### What was added

| Path | Purpose |
|---|---|
| `ts/package.json`, `ts/tsconfig.json` | npm package (dev dependencies `typescript` and `@types/node`, strict compiler settings, `build`, `test` and `smoke` scripts) |
| `ts/src/stats.ts` | Percentiles, Wilson interval, PSI, KS distance and critical value |
| `ts/src/traces.ts` | Strict span and record validation, JSONL parse/load/export, request spans, span/record conversion |
| `ts/src/monitor.ts` | Windowed monitor with configuration validation |
| `ts/src/synthetic.ts` | Seeded synthetic streams, eight fault scenarios, finite self-check |
| `ts/src/replay.ts`, `ts/src/cli.ts` | Replay of a trace file and the command line (`--selfcheck`, `--write-fixture`, `--replay`) |
| `ts/test/*.test.ts` | Tests on `node:test` for statistics, traces, monitor, CLI and parity with Python |
| `tests/test_llmops_typescript.py` | Runs the TypeScript suite from the Python discovery command |

### Requirement coverage

Requirement IDs in this appended section follow the numbering of the current requirement list (R01 prompt engineering, R02 quality lifecycle, R03 evaluation and A/B, R04 monitoring of live systems, R05 TypeScript and Python, R06 experiment-to-production engineering, R13 observability and tracing). The earlier table in this file uses an older numbering.

| IDs | Behaviour | Implementation | Tests |
|---|---|---|---|
| R05 (TypeScript alongside Python) | A TypeScript component for LLM operations: strict trace loading, windowed statistics, drift detection, replay CLI; a Python reference implementation of the same logic is compared against it on shared trace files | `ts/src/stats.ts`, `ts/src/traces.ts`, `ts/src/monitor.ts`, `ts/src/replay.ts`, `ts/src/cli.ts` | `ts/test/parity.test.ts`, `ts/test/monitor.test.ts`, `ts/test/stats.test.ts`, `ts/test/traces.test.ts`, `ts/test/cli.test.ts`, `tests/test_llmops_typescript.py` |
| R04 | p50/p95/p99 latency, proxy rates and PSI/KS drift per window with injected faults and a no-alert control | `ts/src/monitor.ts`, `ts/src/stats.ts`, `ts/src/synthetic.ts` | `ts/test/monitor.test.ts`, `ts/test/stats.test.ts` |
| R13 | Span-style traces: strict loading with line-numbered errors, duplicate and orphan span detection, no-overwrite export, replay through the monitor | `ts/src/traces.ts`, `ts/src/replay.ts` | `ts/test/traces.test.ts`, `ts/test/cli.test.ts`, `ts/test/parity.test.ts` |
| R03 | Paired offline comparison between two implementations on identical inputs: status, window count, alert kinds and each alert are compared. This is an implementation-parity check, not a prompt A/B experiment; the prompt-version A/B comparison stays in the Python module | `ts/test/parity.test.ts` | `ts/test/parity.test.ts` |
| R06 | Reproducible build and test path (`tsc`, `node:test`), finite self-check with exit codes, refusal to overwrite exports, one discovery command that covers both languages | `ts/package.json`, `ts/src/cli.ts`, `tests/test_llmops_typescript.py` | `ts/test/cli.test.ts`, `tests/test_llmops_typescript.py` |

R01 (prompt engineering for text and image models) and R02 (quality lifecycle) keep their existing implementation in `portfolio/llm_quality_ops.py`; the TypeScript package adds no prompting capability and no image-model work.

### Behaviour that is tested to fail

Invalid percentile arguments and non-finite or negative samples, invalid Wilson arguments, PSI/KS with empty or non-finite input and invalid bin counts, invalid monitor configuration (window length, minimum counts, ratio, margin, bins, alpha, unknown drift feature), too few reference records, no current records, invalid records, malformed JSON lines with their line number, empty trace files, duplicate span ids, orphan parents, bad status, negative durations, non-object lines, non-finite numbers on export, refusal to overwrite an existing file, CLI exit code 2 for missing files, bad `--reference-count`, bad `--window-ms`, unknown flags, missing or conflicting modes and unknown scenarios, and agreement of both implementations on rejecting the same invalid trace files.

### Run

See the README section "TypeScript LLM-ops monitor with Python parity (offline)". In short: `npm --prefix ts install`, `npm --prefix ts run build`, `npm --prefix ts test`, and the finite check `node ts/dist/src/cli.js --selfcheck --seed 17`.

### Limitations

- All data are synthetic. The TypeScript generator is a small seeded PRNG (SHA-256 seed mixing, `mulberry32`, Box-Muller) and does not reproduce the NumPy streams, so the self-check and the Python self-check observe different samples. Parity is established on shared trace files only, and only on the scenarios and seeds listed in `ts/test/parity.test.ts`.
- Numeric parity is asserted with a relative tolerance of 1e-9 on `observed` and `threshold`; status, window count, alert kinds, windows, metrics and directions must be equal. Bit-for-bit equality is not claimed.
- `JSON.parse` rejects `NaN` and `Infinity` literals that Python's `json.loads` accepts, so the TypeScript loader is stricter for those inputs. Both implementations reject non-finite numbers in the validated span fields.
- Monitoring is offline replay, not live monitoring and not a production deployment. Alert thresholds are the same uncalibrated defaults as in Python (ratio 1.5, margin 0.05, PSI 0.25, KS alpha 1e-4), and fault scenarios are single fixed-size shifts, so detection of them does not estimate real detection rates or delay. The self-check and the control tests use fixed seeds; a different seed can produce a false alarm at the configured KS alpha.
- Hallucination figures are proxies, as in the Python module. The package does not implement prompt comparison, a generator, or any image-generation prompting.
- The trace format is span-style, not an OpenTelemetry exporter, and no observability product is used.
- The parity tests require the Python environment of this repository. When it is missing they fail, unless `LLMOPS_SKIP_PARITY=1` is set, in which case they are reported as skipped.
- The nested run (`tests/test_llmops_typescript.py` starting `npm test`, which starts Python replays) lengthens the discovery command. No timing or pass result is recorded in this documentation; results come from running the commands.

## Image-prompt lab: prompt contract, fidelity scoring and feedback A/B (appended section)

This section was appended later. Everything above is unchanged, and no existing source, test, result or document line was modified. `ts/package.json` gained two scripts (`test:lab`, `smoke:lab`); the existing `build`, `test` and `smoke` scripts are untouched.

### What was added

| Path | Purpose |
|---|---|
| `ts/src/rng.ts`, `ts/src/jsonl.ts` | Seeded random source; strict and lenient JSONL parsing; no-overwrite JSONL writer |
| `ts/src/imageprompt.ts` | Strict image-spec contract, three prompt templates, token budget with recorded drops, derived generation seed, batch compile with digest |
| `ts/src/fidelity.ts` | Annotation contract, six fidelity checks, per-variant summary with Wilson intervals, paired comparison of two variants |
| `ts/src/feedback.ts` | Feedback JSONL cleaning with counted reasons and a reject-ratio guard |
| `ts/src/abtest.ts` | Hash assignment, sample-ratio check, paired and user-clustered bootstrap, decision rule, feedback analysis |
| `ts/src/labsynthetic.ts` | Synthetic specs, annotations and feedback with injected defects; demo file writer; 10-check self-check |
| `ts/src/labcli.ts` | Command line: `--selfcheck`, `--write-demo`, `--compile`, `--clean`, `--ab`, `--fidelity` |
| `ts/test/imageprompt.test.ts`, `fidelity.test.ts`, `feedback.test.ts`, `abtest.test.ts`, `labcli.test.ts` | `node:test` suites for the modules above and the compiled CLI |
| `tests/test_promptlab_typescript.py` | Runs `npm --prefix ts run test:lab` from the Python discovery command |

Reused from existing code: `ValidationError`, `isNum` and `wilson` from `ts/src/stats.ts`, the test helpers `tempDir` and `removeDir` from `ts/test/helpers.ts`, and the conventions of `ts/src/cli.ts` (strict `parseArgs`, exit codes, no-overwrite writers).

### Requirement coverage

Requirement IDs follow the numbering used in the previous appended section.

| IDs | Behaviour | Implementation | Tests |
|---|---|---|---|
| R01 (image-generation part, partial) | Structured prompt contract for image models: strict spec validation, versioned templates, token budget with an explicit drop order, refusal when mandatory parts do not fit, deterministic seeds and batch digests; fidelity of generated images measured against the spec from recorded annotations and compared across prompt versions | `ts/src/imageprompt.ts`, `ts/src/fidelity.ts` | `ts/test/imageprompt.test.ts`, `ts/test/fidelity.test.ts` |
| R02 (partial) | Offline experiment-to-decision chain: compile prompt versions, score recorded outputs, clean feedback, analyse the experiment, and block the verdict when assignment or sample size is not trustworthy. The monitor from the earlier section covers the replay side; nothing here observes a production system | `ts/src/labsynthetic.ts` (`runLabSelfCheck`), `ts/src/abtest.ts` | `ts/test/labcli.test.ts`, `ts/test/abtest.test.ts` |
| R03 (partial) | Feedback to measured decision: stable assignment, sample-ratio check, user-clustered bootstrap interval for the rate difference, verdict rule with a minimum effect and a minimum sample, paired bootstrap for prompt versions on shared specs | `ts/src/abtest.ts`, `ts/src/feedback.ts`, `ts/src/fidelity.ts` (`compareFidelityPaired`) | `ts/test/abtest.test.ts`, `ts/test/fidelity.test.ts`, `ts/test/labcli.test.ts` |
| R05 | Further strict TypeScript (strict compiler settings, typed contracts, `node:test`) in the same package as the monitor | all `ts/src/*.ts` files listed above | all `ts/test/*.test.ts` files listed above |
| R06 (partial) | Finite self-check and CLI with defined exit codes, no-overwrite writers, deterministic digests, one discovery command covering both languages | `ts/src/labcli.ts`, `ts/src/jsonl.ts`, `ts/package.json` | `ts/test/labcli.test.ts`, `tests/test_promptlab_typescript.py` |
| R07 (partial) | Data cleaning for evaluation: line-level validation with reasons, duplicate and conflicting event ids, cross-variant users, superseded events, dropped free-text fields, refusal of mostly broken files, cleaning counts checked against known injected defects | `ts/src/feedback.ts`, `ts/src/labsynthetic.ts` (`syntheticFeedback`) | `ts/test/feedback.test.ts`, `ts/test/labcli.test.ts` |

### Behaviour that is tested to fail

Non-object, unknown-key, bad-id, out-of-range count, duplicate or malformed colour, unknown style, quote, semicolon, line-break, over-long and conflicting (forbidden versus required) spec fields; invalid token budgets and seeds, unknown template versions, mandatory parts above the budget, empty batches and duplicate spec ids; malformed annotations (unknown keys, inconsistent presence and count, bad types and lengths), annotations for unknown specs or repeated for the same spec and variant; paired comparison with a missing variant, identical variant names, too few shared specs or an invalid minimum; every feedback rejection reason with its line number, conflicting repeated event ids, mostly broken files, empty input and invalid options; invalid bootstrap input and options, invalid clusters, assignment imbalance, small samples, missing arms and invalid analysis options; CLI exit code 2 for missing modes, conflicting modes, bad seeds, unknown flags, unreadable or invalid files, overwrite attempts and missing required options, and exit code 3 for untrustworthy analyses.

### Run

See the README section "Image-prompt lab: prompt contract, fidelity scoring and feedback A/B (offline)". In short: `npm --prefix ts install`, `npm --prefix ts run build`, `npm --prefix ts run test:lab`, and the finite check `node ts/dist/src/labcli.js --selfcheck --seed 17`. Latest worker validation (this supersedes the authoring-session state in which nothing had been compiled or run): `npm --prefix ts install` completed; `npm --prefix ts run test:lab` exited 0 with 53 tests run, 53 passed, 0 failed, 0 skipped; `npm --prefix ts run build` exited 0; `node ts/dist/src/labcli.js --selfcheck --seed 17` exited 0 with all_passed true and 10 of 10 checks. Self-check estimates on seeded synthetic data (assumed error rates, so they validate the pipeline only): identical-outcomes control on 300 specs, difference 0, verdict inconclusive; fidelity pass-rate difference estimated at 0.260 (95% interval 0.180 to 0.337) between control and treatment versions, check passed; cleaning 1835 lines to 1790 events with the defects found equal to the injected ones; observed feedback arm rates 0.426 vs 0.600 with a difference interval of 0.128 to 0.221 (301/299 users); 100 vs 300 users gave chi-square 100.0 and invalid_assignment; 10 vs 10 users gave insufficient_data; 3 of 5 rejected lines led to refusal. These are software checks and one seeded synthetic self-check, not template quality, detection-rate or production results. Only seed 17 was run, the Node.js version was not recorded, and the Python wrapper test and the earlier monitor suites were not run. Rerun the commands to reproduce them.

### Limitations

- No image model is called and no pixels are read. Fidelity is computed from structured annotations that a human annotator or a separate vision model would have to supply. The quality of those annotations is outside this component. Real image-model prompting experience is therefore not demonstrated by this code.
- The per-version error rates in `ts/src/labsynthetic.ts` are assumed values that plant a known difference. A recovered difference shows that the pipeline works; it is not evidence that one template is better for any real model. The self-check includes an identical-outcomes control that must give no verdict.
- Prompt templates, ranks and the default budget of 75 estimated tokens are design choices. The token estimate is not the tokenizer of any model.
- Feedback and annotations are recorded or synthetic files. There is no live traffic, no routing of users, no deployment and no live feedback loop. Assignment is a hash function whose balance is checked after the fact.
- The sample-ratio check assumes a 50/50 split of two variants. Decision thresholds (95% interval, minimum 30 users or specs, minimum effect 0 by default) are uncalibrated defaults. Repeated looks at growing data are not corrected for.
- The bootstrap assumes users (feedback) or specs (fidelity) are independent units. Cleaning removes users seen under both variants, which can bias the sample if such users differ from the rest.
- Synthetic seeds are fixed in the self-check and tests. A different seed could, in principle, produce an unlucky assignment imbalance or interval in a test that asserts a planted effect.
- Fields other than the six feedback fields are dropped on purpose; this component does not process free-text comments.
- The earlier monitor, its limitations and its parity tests are unchanged and are not extended to the new data.
