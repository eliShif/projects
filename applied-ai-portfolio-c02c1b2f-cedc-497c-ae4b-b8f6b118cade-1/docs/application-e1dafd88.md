# pandas analysis and LLM enrichment pipeline

Three additive modules built on the telemetry lab generator (`portfolio.telemetry.make_dataset`)
and the log warehouse (`portfolio.log_warehouse.etl.screen/load`):

- `portfolio/pandas_analysis.py` - warehouse tables read into pandas, per-actor feature
  engineering, data-quality profile, SQL/pandas reconciliation, a supervised scikit-learn
  detector compared with the existing IsolationForest protocol, and a findings and
  recommendations step.
- `portfolio/llm_quality.py` - a language-model enrichment and validation step over the same
  actors, with schema validation, value cross-checking, bounded retries, abstention and a
  call budget.
- `portfolio/model_selection.py` - a cross-validated hyperparameter grid over two model
  families, with selection on validation only.

Existing modules, tests and result files are unchanged.

## Requirement coverage

| Area | Implementation | Tests |
|---|---|---|
| Python with pandas, NumPy and scikit-learn | pandas: `read_events` (`read_sql_query`), `build_features` (`pivot_table`, `groupby().agg`, `join`), `attach_labels` (`merge(validate='one_to_one')`), `data_quality`, `check_split_integrity`; NumPy: `max_window_count` (`argsort`, `cumsum`, `searchsorted`); scikit-learn: `candidate_models` (`Pipeline`, `StandardScaler`, `LogisticRegression`, `RandomForestClassifier`), `permutation_importance`, `DummyClassifier`, metrics; all in `portfolio/pandas_analysis.py` | `FeatureTests`, `WindowCountTests`, `DataQualityTests`, `LabelAndSplitTests`, `ExperimentTests` in `tests/test_pandas_analysis.py` |
| SQL | `EVENTS_SQL` (join of fact and dimension tables) and `ACTOR_COUNTS_SQL` (`GROUP BY`) compared with the pandas result by `reconcile_with_sql`, on top of the warehouse schema in `portfolio/log_warehouse/etl.py` | `WarehouseTests` in `tests/test_pandas_analysis.py`; `tests/test_log_warehouse.py` for the schema and checks |
| ML fundamentals: supervised learning, feature engineering, metrics, validation | `supervised_experiment`: fit on train, model choice by validation average precision, threshold chosen on validation only, one test scoring, comparison with a majority baseline and with the existing IsolationForest protocol (`isolation_forest_baseline`); `select_threshold`, `evaluate` | `ThresholdTests`, `ExperimentTests` (`test_supervised_model_beats_the_majority_baseline_on_test`, `test_comparison_and_importance_are_reported`, `test_run_is_deterministic`) in `tests/test_pandas_analysis.py` |
| Developing and improving models | Candidate comparison, validation-based selection and permutation importance in `supervised_experiment`; hyperparameter grid and cross-validation in `portfolio/model_selection.py` | `ExperimentTests` in `tests/test_pandas_analysis.py`; `BuildModelTests`, `CrossValidationTests`, `TuneTests` in `tests/test_model_selection.py` |
| LLM-based pipeline for validation and quality checks | `validate_response`, `enrich_actor`, `run_enrichment`, `summarize`, `run` in `portfolio/llm_quality.py`, fed by the warehouse and the pandas feature table | `ValidateTests`, `EnrichActorTests`, `PipelineTests`, `RunTests`, `CommandLineTests` in `tests/test_llm_quality.py` |
| Prompting and LLM interfaces | `system_prompt`, `build_messages` (numeric features only, data framed as untrusted) and the `generate(messages, seed, max_tokens)` interface shared with `LocalLM` and `HostedLM` | `PromptTests`, `EnrichActorTests` in `tests/test_llm_quality.py` |
| Patterns and data-quality issues | `data_quality`, `reconcile_with_sql`, `flagged_by_scenario`, permutation importance, per-category counts in `llm_quality.summarize` | `DataQualityTests`, `WarehouseTests` in `tests/test_pandas_analysis.py`; `FlaggedByScenarioTests` in `tests/test_pandas_insights.py`; `PipelineTests` in `tests/test_llm_quality.py` |
| Findings and recommendations | `insights`, `render` in `portfolio/pandas_analysis.py` | `InsightsTests`, `RunInsightsTests` in `tests/test_pandas_insights.py`; `test_run_is_clean_and_writes_outputs` in `tests/test_pandas_analysis.py` |

Success and failure paths covered by the tests: clean runs exit 0; injected data defects,
duplicate or unlabeled actors, overlapping splits, warehouse rejections, conflicting stored events,
single-class validation data and out-of-range arguments raise errors or exit non-zero; malformed,
mismatched or hallucinated model replies are rejected, retried a bounded number of times and then
abstained.

## pandas analysis data flow

```
telemetry.make_dataset (train / validation / test, disjoint actors and time ranges)
  -> load_events_to_warehouse  (timestamps shifted onto 2026; log_warehouse screen + load)
  -> read_events               (pandas.read_sql_query)
  -> check_split_integrity, data_quality
  -> build_features            (one row per actor)  -> reconcile_with_sql
  -> attach_labels
  -> supervised_experiment     (fit train; select on validation; score test once)
  -> isolation_forest_baseline (existing unsupervised protocol, same splits)
  -> summary.json + REPORT.md
```

Features per actor: event counts per kind, event count, distinct countries and IPs, time span,
production secret reads, the largest number of login failures in any 120 s window
(`max_failures_120s`) and the failure ratio.

Design choices:

- Labels are never an event field. They are merged on the actor id after the features exist.
- Model choice uses validation average precision. The decision threshold maximises validation
  F1; ties go to the higher cutoff, as in `portfolio.telemetry`.
- Loading raises `ValueError` if the warehouse rejects or conflicts with any record, so a
  shrunken dataset cannot reach the model.
- `--out/telemetry_warehouse.db` is deleted and rebuilt on each run; it is an output of the command.

## LLM enrichment data flow

```
make_dataset (test-style split) -> warehouse load -> read_events -> data_quality
  -> build_features -> attach_labels
  -> run_enrichment: per actor  build_messages -> lm.generate -> validate_response
       rejected -> retry with the rejection code (max_attempts) -> abstain
       accepted -> low confidence? abstain : keep
       call budget used up -> skipped
  -> summarize -> summary.json, enrichment.json, REPORT.md
```

A reply is accepted only if all of the following hold (`validate_response`):

1. One JSON object can be extracted (first `{` to last `}`), at most 2000 characters.
2. The keys are exactly `actor`, `suspicious`, `category`, `confidence`, `evidence`.
3. `actor` equals the requested actor; `suspicious` is a boolean; `category` is one of
   `CATEGORIES`; `confidence` is a finite number in [0, 1].
4. `evidence` has 1 to 4 items `{feature, value}`; the feature is a known feature column and
   the value equals the value computed by pandas (a hallucinated number is rejected).
5. `suspicious` agrees with the category (`normal_activity` is not suspicious, attack
   categories are).

Rejection codes: `not_json`, `too_long`, `schema`, `wrong_actor`, `bad_category`,
`evidence_mismatch`, `inconsistent`. Actors whose id does not match a conservative pattern are
abstained without a model call. Abstained and skipped actors are excluded from the agreement
table and are not counted as negative predictions.

`RuleFixtureLM` is the model used by the tests and the command line: a fixed rule over the
feature block with optional injected faults (`--fault-every N`, `--persistent-faults`). Any
object with the same `generate` interface can replace it.

## Findings and recommendations step

`portfolio/pandas_analysis.py` adds a short reporting step on top of the experiment; most sentences come from the run's numbers and the closing seed-repeat recommendation is fixed template text:

- `flagged_by_scenario(part, scores, threshold)` groups the test actors by generator scenario
  (`groupby`) and counts how many score at or above the validation-chosen threshold. For attack
  scenarios this is the detection count; for `benign` it is the false-positive count. The result is
  stored as `supervised.test_by_scenario` in `summary.json`.
- `insights(summary)` turns numbers that are already in the summary into `findings` (model against
  Isolation Forest and the majority baseline, the largest permutation importance, scenarios with
  missed actors, benign false positives, integrity status) and `recommendations` (resolve integrity
  problems first, whether the supervised model justifies replacing the unsupervised baseline,
  inspect missed scenarios, add external context for maintenance episodes, repeat over seeds). Most
  sentences are built from numbers in the summary and change with the results. The closing
  recommendation to repeat the experiment over several seeds is fixed template text that is always
  appended, whatever the numbers are; it states the one-seed limit and is not a data-driven result.
- `run` stores the result as `insights` in `summary.json`, and `render` writes it as the
  "Findings and recommendations" section of `REPORT.md` before "Limits".

Failure paths covered: a score vector of the wrong length is an error; a summary missing a required
key raises `KeyError` instead of producing a partial report; integrity problems are placed first in
the recommendations; a supervised model that does not beat Isolation Forest produces a "do not
replace" recommendation rather than a positive claim.

## Run

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q portfolio tests
.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60
```

Optional additional commands (not the recorded validation smoke command, see "Verification record"):

```sh
.venv/bin/python -m portfolio.uncertainty --out /tmp/uncertainty-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60 --draws 500
.venv/bin/python -m portfolio.llm_quality --out /tmp/llm-smoke --episodes 40 --fault-every 5
.venv/bin/python -m portfolio.model_selection --out /tmp/selection-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60 --folds 3
```

`portfolio.pandas_analysis` exit codes: 0 clean, 1 integrity problem (data quality or SQL/pandas
mismatch), 2 invalid arguments (episodes per split must be in 40..270).
`portfolio.llm_quality` exit codes: 0 clean, 1 integrity problem, 2 invalid arguments
(episodes 8..270, `--max-attempts` at least 1, `--min-confidence` in [0, 1]). Each command writes
its results into `--out`; scores are generated by each run. The pandas smoke command is finite,
writes only under `--out` and prints one JSON line.

## Verification record

This section states what the execution record of the current tree contains. It is the only
verification record in this guide.

The runner's validation of 2026-12-18 (recorded in the runner's execution manifest; a runner-generated copy with a `verified-` infix may sit next to the maintained files and its name changes with every generation, and `VALIDATION.md` is the earlier 2026-12-08 record)
lists three commands, each with exit code 0:

| Step | Command | Recorded result |
|---|---|---|
| Tests | `.venv/bin/python -m unittest discover -s tests -v` | exit 0; the manifest reports 222 tests passed |
| Build | `.venv/bin/python -m compileall -q portfolio tests` | exit 0 |
| Smoke | `.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60` | exit 0 |

The 222-test count comes from the runner's manifest and covers the whole suite, including the
earlier modules and the new test files. The smoke command is the one listed under "Run". This
guide does not reproduce the printed JSON line of the smoke run: it is a single seed of small
synthetic data, so it shows that the pipeline runs end to end and is not evidence of
generalisation or real detection. Run the commands in "Run" to see the values for a given checkout.

Not part of that record:

- The `portfolio.uncertainty`, `portfolio.model_selection` and `portfolio.llm_quality` smoke
  commands. They were not run as the validation smoke command. Their behaviour is covered by the
  unit tests in the suite (`tests/test_uncertainty.py`, `tests/test_model_selection.py`,
  `tests/test_llm_quality.py`), which are included in the 222-test full run, but no separate run of
  any of the three commands is recorded and no printed value from them is stated in this guide.
- The pandas-free skip path described in "Dependency handling" (pandas was installed).
- Publishing onto a remote revision that has advanced beyond the pinned source commit. That is
  a separate merge step that was not performed here. The extension adds new modules, tests and
  guides and also appends sections to `README.md`, `DOCUMENTATION.md`, `CODE_MAP.md` and
  `EXERCISES.md`; those documents can conflict when merged onto an advanced remote, and no
  conflict resolution was attempted or tested. After merging, re-run the install, test, build and
  smoke commands.

`VALIDATION.md` in the repository root is the earlier 2026-12-08 record for the log warehouse run
(98 tests, 319 events) and does not cover this extension. Tests in this guide that assert specific
counts, for example `RunTests.test_recoverable_faults_are_retried_and_counted` (40 accepted, 0
abstained, 48 calls with `--fault-every 5`), are unit-test assertions with the scripted
`RuleFixtureLM`; they show validation and retry behaviour, not model quality, and they do not
exercise abstention or the call budget (those paths are covered by other unit tests in
`tests/test_llm_quality.py`).

## Documentation files in this checkout

Maintained documents: `README.md`, `DOCUMENTATION.md` (index), `CODE_MAP.md`, `EXERCISES.md`,
`HISTORY.md`, `VALIDATION.md` (2026-12-08 log warehouse record), `docs/application-ab6448aa.md`
and this guide. `UPSTREAM.md` (source and extension provenance) and `EMPLOYER_CONTEXT.md` were
added by the earlier log warehouse extension (see "Added files" in `docs/application-ab6448aa.md`);
this extension does not change them. The earlier research guides under `docs/` and the reports
under `results/` come from the original project and are unchanged.

Runner-generated copies with a `verified-` infix may appear next to the maintained documents. They are produced by the runner, are not edited by hand, their names change with every generation. `DOCUMENTATION.md` ends with a runner-added "Current version" link to such a copy; the maintained documents remain the reference.

## Dependency handling

pandas is declared only in `requirements-analysis.txt`; `requirements.txt` is unchanged. The test
modules `tests/test_pandas_analysis.py`, `tests/test_pandas_insights.py`, `tests/test_llm_quality.py`
and `tests/test_model_selection.py` are intended to skip when pandas is missing, so setup sequences that install only
`requirements.txt` still run `python -m unittest discover -s tests -v` without an `ImportError`.
Install `requirements-analysis.txt` to run them. This pandas-free path was not run in the worker
environment (pandas was installed); it is by design, not observed.
A skipped module is not a pass: the pandas and LLM-validation behaviour is only exercised when pandas is
installed. The earlier extension (`docs/application-ab6448aa.md`) states that no new dependency is added;
that statement describes the log warehouse and sports ETL code, which still need no pandas.

## Malformed and adversarial model replies

`validate_response` treats any reply that cannot be parsed as one JSON object as `not_json`, including
replies whose nesting is deep enough to make the C JSON scanner raise `RecursionError` (a reply of at most
2000 characters can contain about 1990 opening brackets). Such a reply goes through the normal path:
retry with the rejection code, then abstain. Regression tests:
`test_deeply_nested_brackets_are_rejected_not_raised` (`ValidateTests`) and
`test_deeply_nested_reply_is_retried_and_then_abstained` (`EnrichActorTests`) in `tests/test_llm_quality.py`.

A reply can also carry an integer literal of several hundred digits (for example
`"confidence": 1000...0`). Such a literal parses as a Python `int`, but `math.isfinite` raises
`OverflowError` for an `int` that does not fit a float. `_number` in `portfolio/llm_quality.py`
converts with `float(value)` inside `try/except OverflowError` and treats a non-representable integer as
not a number. Both `confidence` and evidence `value` go through `_number`, so the reply is rejected with
code `schema`, retried with the rejection code and then abstained like any other invalid reply. An
integer that is large but still representable as a float (for example `10**300`) is compared with the
computed feature value and rejected as `evidence_mismatch`. Regression tests in
`tests/test_llm_quality.py`: `test_huge_integer_literals_are_rejected_not_raised` and
`test_large_but_representable_integer_is_a_normal_mismatch` (`ValidateTests`), and
`test_huge_integer_reply_is_retried_and_then_abstained` and
`test_huge_integer_reply_does_not_stop_the_run` (`EnrichActorTests`).

## Hyperparameter search and cross-validation (`portfolio/model_selection.py`)

`portfolio/model_selection.py` is built on top of `portfolio/pandas_analysis.py`; the existing modules are
unchanged. It reuses the warehouse round trip, `build_features`, `attach_labels`, `check_split_integrity`,
`select_threshold`, `evaluate` and `isolation_forest_baseline`, and adds the parts of the supervised workflow that the
first experiment did not cover:

| Area | Implementation | Tests |
|---|---|---|
| Hyperparameter grid over two model families | `GRID` (logistic regression `C`; gradient boosting `n_estimators` and `max_depth`) and `build_model`, which rejects unknown models and wrong parameter sets | `BuildModelTests` in `tests/test_model_selection.py` |
| Cross-validation on the train split | `cv_average_precision`: `StratifiedKFold` (shuffled, seeded) with `cross_val_score(scoring='average_precision')`; invalid fold counts, shape mismatches and classes with fewer rows than folds raise `ValueError` | `CrossValidationTests` |
| Selection and validation discipline | `tune`: every configuration gets a train cross-validation score and a validation score; the configuration with the highest validation average precision is selected (ties: higher CV mean, then name); the threshold is chosen on validation; only the selected model scores the test features | `TuneTests` (`test_selection_follows_validation_average_precision`, `test_test_labels_do_not_influence_selection_or_threshold`, `test_single_class_validation_split_is_an_error`, `test_invalid_tables_are_errors`) |
| Comparison and reporting | `run` and `render` compare the selected model with the majority baseline and the IsolationForest protocol and write `summary.json` and `REPORT.md` | `RunTests`, `CommandLineTests` |

The command prints one JSON line with the selected configuration, test F1, test ROC-AUC and integrity problems.
Exit codes: 0 clean, 1 integrity problem, 2 invalid arguments (episodes outside 40..270, folds below 2 or larger
than the number of positive train actors). It writes `summary.json`, `REPORT.md` and
`model_selection_warehouse.db` under `--out`.

Limits of this module: the data is synthetic and the grid has five configurations, so the validation score of the
selected configuration is optimistic. Cross-validation folds are shuffled, not time-ordered. There is one seed per
split and a single test scoring. The module's smoke command has no recorded run, and no figure from it is quoted in
this document.

## Related documents

- Earlier extension (log warehouse and sports ETL): [docs/application-ab6448aa.md](application-ab6448aa.md).
- Navigation and learning tasks: [CODE_MAP.md](../CODE_MAP.md), [EXERCISES.md](../EXERCISES.md).

## Limits

- All data is synthetic and comes from a seeded generator. Scores do not measure real attack
  detection, and no business impact is shown.
- The pandas features are designed from the same scenario families that produce the labels, so
  the supervised scores are optimistic for unseen behaviour.
- Authorized production maintenance is deliberately ambiguous without external context; errors
  on those episodes are expected.
- One seed per split and a single test evaluation; no repeated-seed variance.
- The threshold is chosen on a small validation split.
- Per-actor loops over a few thousand events: no scale or latency measurement.
- No language model was run against the warehouse. The LLM step is tested with scripted and
  rule-based fixture models only, so the report describes validation and abstention behaviour,
  not model quality. No hosted API was called and no cost or latency was measured.
- Only numeric feature summaries are sent to the model; free-text enrichment is not covered, and
  no data-enrichment pipeline over real sources is included.
- Cited-value checking shows that a number matches the feature table, not that the reasoning
  behind it is correct.
- The findings text is template-based on one seed of synthetic data; it has not been used with
  business stakeholders.
- Nothing here covers deployment, production evaluation or datasets beyond a few thousand rows.
- The existing limits of the log warehouse and the telemetry lab still apply.

## Statistical uncertainty of detector comparisons (`portfolio/uncertainty.py`)

The earlier modules report one test score per detector. `portfolio/uncertainty.py` adds the statistics needed to
judge whether a difference between two detectors is larger than the sampling error of a small test split. The
existing modules are unchanged; the new module reuses `model_selection.prepare` (warehouse round trip, pandas
feature table, split-integrity and SQL/pandas reconciliation), `pandas_analysis.candidate_models` and
`select_threshold`, `common.wilson` and the telemetry lab's IsolationForest protocol.

| Area | Implementation | Tests |
|---|---|---|
| Statistics: confidence intervals | `wilson_intervals` (precision, recall, false-positive rate; `None` when a denominator is 0); `bootstrap_intervals` (percentile bootstrap over actors for precision, recall, F1, false-positive rate; resamples where a rate is undefined are counted in `undefined_draws`, not zero-filled) | `WilsonTests`, `BootstrapTests` in `tests/test_uncertainty.py` (hand-computed confusion counts, determinism, narrowing with sample size, degenerate interval for a perfect detector) |
| Statistics: paired comparison and test | `paired_f1_difference` (both detectors scored on the same resampled actors), `mcnemar_exact` (exact binomial test on discordant actors), `verdict` (`supported` only when the interval excludes 0 and the test agrees in direction; one-sided evidence is `mixed`) | `PairedAndTestTests`, `VerdictTests`, `CompareTests` (p-value checked against the hand-computed binomial `2 * 9 / 256`; a clearly better detector is `supported`; two detectors with identical error counts are `not_distinguishable`) |
| Python with pandas, NumPy and scikit-learn | NumPy resampling and vectorised confusion counts; `fit_selected` and `isolation_scores` reuse the pandas feature table and scikit-learn pipelines | `PipelineTests` (agreement with `supervised_experiment`, flipped test labels leave model, threshold and scores unchanged) |
| ML validation discipline | The selection rule (validation average precision) and the validation-only threshold of `supervised_experiment` are reused; test scores are produced once | `test_fit_selected_agrees_with_the_supervised_experiment`, `test_test_labels_do_not_influence_selection_or_threshold` |
| Reporting findings | `render` writes a Markdown report with both interval types, the paired difference, the test and a plain-language verdict | `test_run_writes_report_and_summary` |
| Failure paths | invalid labels, predictions, draws, alpha or detector names raise `ValueError`; an empty split raises; an integrity problem gives exit code 1; invalid command-line values give exit code 2 before any output is written | `InvalidInputTests`, `test_empty_split_is_an_error`, `test_integrity_problem_gives_exit_code_one`, `test_invalid_sizes_and_draws_are_errors_before_any_work`, `CommandLineTests` |

The statistics functions need only NumPy and SciPy. The pipeline functions import pandas and scikit-learn lazily, and
the pipeline and command-line test classes skip when pandas is missing (a skipped class is not a pass; install
`requirements-analysis.txt`).

### Run

```sh
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest tests.test_uncertainty -v
.venv/bin/python -m portfolio.uncertainty --out /tmp/uncertainty-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60 --draws 500
```

The command writes `REPORT.md`, `summary.json` and `model_selection_warehouse.db` (rebuilt on each run, shared name
with `portfolio.model_selection`) to `--out`, prints one JSON line with the F1 difference, its interval, the McNemar
p-value, the verdict and integrity problems, and exits 0 on a clean run, 1 on an integrity problem and 2 on invalid
arguments (episodes outside 40..270, `--draws` outside 200..20000).

### Verification status

`tests/test_uncertainty.py` is part of the full test run in the 2026-12-18 record above (exit 0, 222 tests
passed in total). The `portfolio.uncertainty` smoke command itself was not the recorded validation smoke command and
has no recorded run, so no interval or p-value is stated here. Run the commands above to obtain values for a
checkout.

### Limits of this module

- The data is synthetic. The intervals describe sampling error on one generated test split, not real detection.
- Only the test actors are resampled. Training variance, threshold-selection variance and seed variance are not
  included; a repeated-seed experiment would be needed for those.
- With tens of positive actors the intervals are wide and a percentile bootstrap can undercover.
- Wilson intervals assume independent actors; several rates and one pairwise test are reported without a
  multiple-comparison correction.
- Only the supervised detector and the IsolationForest protocol are compared; the majority baseline is reported by
  the earlier modules.

### Repair note: McNemar fixture

An earlier run of `tests/test_uncertainty.py` failed in `test_mcnemar_matches_the_exact_binomial_by_hand` with
`ValueError: y needs both classes`. The defect was in the test fixture, not in `portfolio/uncertainty.py`: the labels
were all positive, and the module's shared label check rejects single-class labels by design. The fixture now has 10
positive and 2 negative actors with 7 actors where only detector a is correct, 1 where only detector b is correct and
4 where both are correct, so the expected p-value is still `2 * (1 + 8) / 256`. The regression test
`test_mcnemar_and_paired_difference_reject_single_class_labels` (`InvalidInputTests`) records that single-class labels
are rejected by `mcnemar_exact` and `paired_f1_difference`. The repaired test file ran in the 2026-12-18 full test run (exit 0) listed in the verification record.

## Merge onto an advanced remote revision

A publication attempt was rejected because the remote project revision had moved past the pinned source
commit and the extension had to be merged first. No code defect was involved, and no merge has been
performed or tested in this workspace (it has no git history to merge with, and no remote content was
available to compare against).

Conflict surface of the extension, so a merge can be reviewed quickly:

- New files, which cannot conflict unless the remote added the same path: `portfolio/pandas_analysis.py`,
  `portfolio/llm_quality.py`, `portfolio/model_selection.py`, `portfolio/uncertainty.py`,
  `tests/test_pandas_analysis.py`, `tests/test_pandas_insights.py`, `tests/test_llm_quality.py`,
  `tests/test_model_selection.py`, `tests/test_uncertainty.py`, `requirements-analysis.txt` and this guide.
- Existing files that received appended sections: `README.md`, `CODE_MAP.md`, `EXERCISES.md` and
  `DOCUMENTATION.md`. `DOCUMENTATION.md` also received one link line inserted into its "Extension documents"
  list, and a runner-added "Current version" section. `HISTORY.md` received only a runner-added "Current version"
  section. If the remote also appended to these, keep both sides: the remote text
  first, then the extension sections, with no existing line reworded.
- `requirements.txt` and all earlier modules, tests and result files are not modified.

After the merge, run the commands under "Run" again (install, tests, build, pandas smoke). The merged tree
needs its own execution record; the record above describes the pre-merge tree only.
