# Walkthrough and change exercises

## 1. Trace a durable queue operation

Run the finite store path:

```text
python3 -m portfolio.service_load --transport store --jobs 8 --clients 4 --copies 3 --out results/exercise_queue
```

Open `operations.json`, `receipts.json`, `faults.json` and `checks.json`. Follow `JobStore.enqueue`, `claim`, `complete` and `fail` in `portfolio/reliable_service.py`.

Questions:

- Why do 24 submissions produce eight jobs? Which SQL constraints and transaction boundaries make that true under concurrency?
- Why is a matching lease token insufficient once its deadline is reached?
- Why must a stale failure report be fenced as carefully as a stale successful completion?
- What does at-least-once processing imply if a future engine sends an external notification before committing its result?

Change exercise: add a test in `tests/core/test_queue_load.py` that reopens the store after a worker failure and completes the retried job. Verify that the attempt count and ordered trace persist. Use only generated fixture content.

## 2. Recompute the observed measurements

Read `portfolio.measurement.distribution` and recompute p50 and p95 from a run's `operations.json`. Compare them with `summary.json`. Distinguish total submission operations, unique jobs, and separately measured drain throughput.

Change exercise: compare one and four client threads in separate output directories. Keep job count and copies fixed. Report each raw run without selecting only the fastest one. Explain why a short closed-loop queue run cannot establish production capacity or end-to-end HTTP latency.

## 3. Follow the original model experiment

After installing the dependencies, read `digits_data`, `fit`, `train_variants` and `quantize` in `portfolio/edge_vision.py`. Run the real-model integration checks:

```text
.venv/bin/python -m unittest tests.test_edge_models -v
```

Questions:

- Which partitions are permitted to affect gradients, checkpoint selection, variant selection and final reporting?
- How does the supervised 24-unit control distinguish a distillation effect from an architecture-size effect?
- What do the temperature factor and KL term change? Why should teacher weights and gradients remain unchanged?
- How do the tests distinguish packed qint8 Linear kernels from merely rounded floating-point weights?

Change exercise: introduce a configurable distillation weight while retaining the existing default. Add boundary tests for invalid weights and confirm that the teacher remains unchanged. Select any new configuration on validation only; reserve a new test protocol if repeated development has used the old test outcomes.

## 4. Audit measurement isolation and selection

Read `schedule`, `choose_variant`, `launch_worker`, `peak_memory` and the measurement protocol. Run:

```text
python3 -m unittest discover -s tests/core -v
.venv/bin/python -m portfolio.smoke --vision
```

The first command is independent of ML packages. The second requires real models trained locally and fails if their dependencies are absent.

Questions:

- Which biases does a balanced four-position schedule reduce, and which clock/frequency/cache effects remain?
- Why is Linux `ru_maxrss` multiplied by 1,024 but macOS `ru_maxrss` is not?
- Why are state-file size, post-load RSS and whole-process peak memory different measurements?
- Why is `selection.json` saved before test evaluation? What should happen if every variant fails a declared budget?

Change exercise: add a batch-32 latency budget to `Config` and selection. Write one accepting and one rejecting case using clearly labeled test fixtures. Update the report and protocol; do not present those fixture values as measured model performance.

## 5. Investigate failure and reproducibility

Use a fresh output directory for each command. Inspect a failed run's `status.json` and logs, then compare them with a completed run's manifest. Do not overwrite the inherited recovery files.

Change exercise: copy a temporary trained artifact in a test, alter one byte and verify that loading fails before deserialization. Compare this with the existing corruption test. Explain what a content hash can establish and why it does not establish independent reproduction or prior training history.

## 6. Plan a target-device study

Before collecting new measurements, specify the device, OS, runtime, thread count, power source, arrival pattern, quality gates and measurement interval. Run all variants with the same declared conditions. If power is studied, use a real sensor or external meter, document its domain/resolution, and distinguish package energy from whole-device or per-model energy.

Until such instrumentation is available, keep energy and power null. Retain the inherited negative latency and quality results when discussing why a smaller model might still be the wrong deployment choice. Record Windows/macOS native validation separately from Linux unit checks. Write a recommendation with explicit eligibility constraints and unresolved deployment experiments.

## 7. Classical vision and signal processing (Python and C++)

Walkthrough. Build the binary with the command in the README section "Classical vision extension", then run `.venv/bin/python -m portfolio.classical_benchmark --require-native --repeats 3`. Read `correlate2d`, `sobel_magnitude` and `detect_edges` in `portfolio/classical_vision.py`, then the matching functions in `cpp/filters.cpp`. Follow one call through `portfolio/classical_native.py` (`_call`, `run_raw`) and compare the printed `max_abs_diff` values with the tolerance in `portfolio/classical_benchmark.py`.

Questions:

- Why do both implementations restrict kernels to odd dimensions? What would an even kernel require you to decide about the anchor and about agreement with `scipy.signal.correlate2d`?
- Why is the threshold relative to the maximum magnitude, and which inputs make that choice fragile (for example a noise-only image)?
- Why does `test_blurring_is_needed_under_heavy_noise` compare two pipelines instead of asserting one absolute score?
- The three timing series in a run mean different things. Which one includes process start-up and text parsing, and why can none of them rank the two languages?
- Why does the FFT require power-of-two lengths here, and what would a Bluestein or mixed-radix extension change in the contract and in the tests?
- Why is `repr(float)` plus 17 significant digits enough for the exact round-trip test, and what inputs (for example subnormal values) are outside that guarantee?

Change exercises:

- Add a median filter to both implementations, wire it into the backend interface and add a reference test plus a native equivalence test that includes a one-pixel image and a kernel larger than the image.
- Add a Canny-style non-maximum suppression step in Python only. Define its success criterion on the synthetic shapes before measuring, and report its effect on precision and recall separately.
- Extend the C++ protocol with an `overlap-add` FIR command for long signals. Add rejection tests for malformed headers and an equivalence test against `numpy.convolve`.
- Replace the direct 2-D correlation with a separable implementation for separable kernels. Keep the existing equivalence tests unchanged and add a case where the kernel is not separable and must be rejected or fall back.
- Add a second synthetic ROI scenario (for example two regions with different peak frames) to `portfolio/classical_vision.py` and test that the curves separate; document that it remains synthetic.

## 8. LLM quality operations (prompt comparison, monitoring, traces)

Walkthrough. Run `.venv/bin/python -m portfolio.llm_quality_ops --seed 17` and read the JSON summary. Then read `portfolio/llm_quality_ops.py` in this order: `make_cases` → `render_messages` → `StubGenerator.generate` → `parse_output` → `score_case` → `evaluate_version` → `compare_evaluations`. Next read `monitor` and the helpers it calls (`latency_stats`, `psi`, `ks_statistic`), and finally `request_spans`, `export_traces_jsonl` and `load_traces_jsonl`. Run `.venv/bin/python -m portfolio.llm_quality_ops --out /tmp/llmops-run` (use a new path each time) and replay the recorded file with `--replay /tmp/llmops-run/traces.jsonl --reference-count 72` to see how a trace file becomes monitor records.

Questions:

- Why must every prompt version see the same cases and seeds, and what does `compare_evaluations` refuse when they differ? What would an unpaired comparison change about the confidence interval?
- The bootstrap resamples cases, not individual repeats. What goes wrong if repeats of one case are treated as independent?
- Why does the stub's result say nothing about prompt quality? Which parts of the comparison code are exercised anyway, and which conclusions would need a real model and a larger case set?
- `grounded_correct` requires a correct answer, valid citation ids and the answer present in the cited text. Construct one output that is correct but not grounded and one that is grounded but wrong; which flag separates each?
- Why are abstention alerts two-sided while citation and format alerts fire only on increases?
- The rate alert uses a Wilson interval against the reference rate plus a margin. What false-alarm behaviour would a plain `rate > reference` rule have on a 200-request window?
- PSI uses reference-quantile bins. Why does a constant reference feature need special handling, and why is the default bin count small?
- Why do windows below `min_window_count` never alert, and what failure could that hide in a low-traffic period?
- The p99 value is computed in this module while p50/p95 come from `measurement.distribution`. How does the test tie the two definitions together?
- Which of the monitored quantities are proxies for hallucination, and which common hallucinations would none of them detect?

Change exercises:

- Add a fourth prompt version (for example one that asks for a one-line justification) and extend `PromptComparisonTests` with a case that the stub must handle without a schema change; decide beforehand what outcome would count as a failure.
- Add a latency alert based on a fixed absolute budget (milliseconds) in addition to the ratio, with tests for both firing and non-firing windows.
- Add a consecutive-window rule (alert only after two bad windows) and show with a test how it trades delay against false alarms on the control stream.
- Extend `export_traces_jsonl` to rotate files by size, keeping the refuse-to-overwrite rule, and add tests for a span whose trace is split across files (the loader should reject it or merge it explicitly).
- Replace the lexical `retrieval_score` with the TF-IDF retriever in `portfolio/retrieval.py`, and check that the drift test on retrieval score still separates a shifted stream from the control.
- Run `--model-dir` with a small local model, record the run with `--out`, and write down which expectations in `run_demo` should not be asserted for a real model and why.

## 9. TypeScript monitor and Python parity (`ts/`)

Walkthrough. Run `npm --prefix ts install`, then `node ts/dist/src/cli.js --selfcheck --seed 17` after `npm --prefix ts run build`, and read the JSON summary. Read the sources in this order: `ts/src/stats.ts` → `ts/src/traces.ts` → `ts/src/monitor.ts` → `ts/src/replay.ts` → `ts/src/cli.ts`. Then write a fixture with `--write-fixture /tmp/spike.jsonl --scenario latency_spike`, replay it with `node ts/dist/src/cli.js --replay /tmp/spike.jsonl` and with `.venv/bin/python -m portfolio.llm_quality_ops --replay /tmp/spike.jsonl --reference-count 600`, and compare the two outputs field by field. Finally read `ts/test/parity.test.ts` to see which fields the test compares and with what tolerance.

Questions:

- Why does the parity test share trace files between the implementations instead of sharing seeds? What would a shared-seed comparison require that the two random generators cannot provide?
- `psi` uses NumPy's linear quantile definition, including the `gamma >= 0.5` branch. What kind of input would expose a one-ulp difference in a bin edge, and why are the edges unlikely to matter for continuous data?
- Why does a constant reference feature need `nextUp`? Which bin does a current value equal to the constant fall in, and which bins do smaller and larger values fall in?
- The TypeScript loader uses `JSON.parse`, which rejects `NaN`, while Python's `json.loads` accepts it. Where does each implementation reject a non-finite number, and does the difference change any exit code?
- Which parity assertions would still pass if both implementations shared the same bug in the Wilson rule, and what independent check in `ts/test/stats.test.ts` guards against that?
- The Python discovery command runs the TypeScript suite through `tests/test_llmops_typescript.py`. What are the failure modes of that nesting (missing `npm`, missing install, a TypeScript failure) and how does each surface?
- Why do the self-check and the tests treat `--seed` as an integer only, and what does the CLI do for `--seed 1.5`?

Change exercises:

- Add a fixed absolute latency budget alert (milliseconds) to both `ts/src/monitor.ts` and `portfolio/llm_quality_ops.py`, with firing and non-firing tests in each language and a parity case.
- Add a `p50_ms` ratio alert in TypeScript only, then extend the parity test so that it fails until the Python side matches. Decide which side should change.
- Add a consecutive-window rule (alert after two bad windows) as an option in `makeConfig`, and test the trade-off between delay and false alarms on the control stream.
- Make `parseTracesJsonl` stream a large file line by line instead of reading it whole, keeping the line-numbered errors, and add a test with a malformed line late in a large file.
- Replace the hand-written `nextUp` with a different approach and keep the constant-reference tests unchanged.
- Add a gradual-drift scenario (a shift that grows over windows) to `ts/src/synthetic.ts` and record in `docs/application-54a5d041.md` how detection delay differs from the fixed-size shifts. Document the result as synthetic.

## 10. Image-prompt lab: contract, fidelity and feedback A/B (`ts/`)

Walkthrough. Run `npm --prefix ts install`, `npm --prefix ts run build`, then `node ts/dist/src/labcli.js --selfcheck --seed 17` and read each check's `detail`. Read the sources in this order: `ts/src/imageprompt.ts` → `ts/src/fidelity.ts` → `ts/src/feedback.ts` → `ts/src/abtest.ts` → `ts/src/labsynthetic.ts` → `ts/src/labcli.ts`. Generate demo files with `--write-demo /tmp/promptlab-demo`, compile them with `--compile ... --version v2_structured`, inspect one line of `prompts.jsonl`, then run `--clean`, `--ab` and `--fidelity` on the same directory and compare the counts in the cleaning report with the injected defects in `syntheticFeedback`. Finally read the five `ts/test/*.test.ts` files of the lab and note which failure each test provokes.

Questions:

- Why does `validateSpec` reject unknown keys, quotes and semicolons instead of escaping them? Which template would break first if they were allowed?
- `compilePrompt` removes the part with the highest rank first and refuses when only rank-0 parts remain. Why is a recorded `dropped` list better than silent truncation, and what does a downstream consumer have to check?
- The token count is an estimate, not a tokenizer of any model. Which decisions in the compiler depend on it, and what would change if a real tokenizer were plugged in?
- Fidelity checks are binary and the pass metric requires every applicable check. What does that hide compared with the mean score, and when would you switch the metric?
- Why is the paired bootstrap used for fidelity but a user-clustered bootstrap for feedback? What goes wrong if events of the same user are resampled independently?
- The sample-ratio check uses a fixed chi-square critical value for 50/50 assignment. What assignment designs does it not cover, and why does a mismatch block the verdict instead of only warning?
- The cleaning step removes users seen under both variants. Which bias could this introduce, and how would you measure how many users it removes?
- The self-check recovers a planted difference. Why does that validate the pipeline but not the templates, and which check in the self-check is the control that shows the pipeline does not invent a difference?

Change exercises:

- Add a fourth template (for example a tag-list style) to `buildParts`, give it a rank table, and add exact-output and budget tests next to the existing ones.
- Add an `exclude` check to the fidelity module for required absence of text, with firing and non-firing tests and an update of `CHECKS`.
- Replace the percentile bootstrap in `ts/src/abtest.ts` by a bias-corrected interval, keep the existing tests unchanged, and add a test on a skewed sample.
- Add a sequential-testing guard that refuses to give a verdict when the analysis is repeated on growing data without a correction, and document what it protects against.
- Feed the cleaned feedback counts (rejected, duplicates, superseded) into the monitor from the earlier section as a data-quality window metric, and add a test where a burst of malformed lines raises an alert.
- Extend `--write-demo` with a second synthetic experiment that has no planted difference, and record in `docs/application-54a5d041.md` how often the verdict is not `inconclusive` across many seeds. Document the result as synthetic.

## 11. Trace-window watch: graded verdicts for request traces (`ts/`)

Walkthrough. Run `npm --prefix ts install`, `npm --prefix ts run build`, then `node ts/dist/src/watchcli.js --selfcheck --seed 17` and read the per-scenario verdicts and the 11 checks. Read the sources in this order: `ts/src/tracewatch.ts` (record contract first, then `watch`) → `ts/src/watchsynthetic.ts` → `ts/src/watchcli.ts`. Write a demo with `--write-demo /tmp/tracewatch-demo --scenario error_surge`, open `baseline.jsonl` and `current.jsonl`, replay them with `--baseline ... --current ... --window-ms 20000`, and map each finding in the output to the rule in `watch` that produced it. Then read `ts/test/tracewatch.test.ts` and, for each test, compute the expected number by hand before reading the assertion.

Questions:

- The latency rule compares p95 with the baseline p95 and uses strict inequality. What happens at exactly 1.25 x, and why does the test pin that boundary?
- A record with both `ungrounded` and `invalid_citation` counts once in the hallucination proxy. Which test would fail if it were counted twice, and which numbers make that visible?
- The warn level fires on the point estimate and the alert level on the lower Wilson bound. What does each level trade off, and how does the choice depend on the window size?
- The PSI and KS rules are tested alone by moving the other rule's limits out of reach through the configuration. What does this say about how correlated the two signals are, and why is that not a test of detection quality?
- `insufficient_data` produces no findings, even when every record in a small window fails. When is that the right behaviour and when would it hide an outage? What would you add to the report to make a silent window visible?
- Windows are evaluated independently. How does the false-alarm probability of the warn level grow with the number of windows, and which correction would you consider?
- The hallucination figure is a proxy built from recorded flags. Which failures does it miss, and which signal would you need to add before calling it a hallucination rate?
- The control check asserts "no alert", not "no warning". Why, and what would a stricter control look like?

Change exercises:

- Add a refusal-rate rule that alerts in both directions (a collapse is also a signal), with firing and non-firing tests in the existing style and an update of the configuration validation.
- Add a gradual-drift scenario (a shift that grows over windows) to `ts/src/watchsynthetic.ts`, check that `first_warn_window` precedes `first_alert_window`, and record in `docs/application-54a5d041.md` how the delay compares with the fixed-size shifts. Document the result as synthetic.
- Replace the fixed `window_ms` with a count-based window option and add tests for uneven arrival times.
- Add a baseline sanity check (for example PSI between the first and second half of the baseline) and report it as a warning in the output.
- Run the self-check logic over many seeds in a throwaway script, count how often the control stream warns, and compare the count with the nominal KS alpha. Record the observation as synthetic and keep the script outside the repository sources unless it gets its own test.
- Export the findings as span-style records using `requestSpans` from `ts/src/traces.ts` and add a round-trip test; note in the documentation that this is a file layout and not an observability integration.
