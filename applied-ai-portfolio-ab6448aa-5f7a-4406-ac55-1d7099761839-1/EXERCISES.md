# Exercises: Sports Event ETL extension

Hands-on tasks for learning `portfolio/sports_etl/`. Each one should be done by
running and changing the code, not only by reading it.

## 1. Guided walkthrough

1. Run `.venv/bin/python -m portfolio.sports_etl --out /tmp/etl-walk` and open
   `/tmp/etl-walk/REPORT.md`. Match every table in the report to the function
   in `pipeline.py` that produced it.
2. Open `raw/play_by_play.jsonl`. Find one record for each rejection reason in
   the report (hint: injected ids end in `-M0`, `-M1`, `-V`, `-T`, `-R`).
3. Read `transform.transform`. Trace by hand what happens to an event id that
   appears twice with different `clock_seconds`.
4. Read `warehouse.load_partition`. Explain why the second load in
   `pipeline.run` reports zero inserted, updated and deleted rows.
5. Open the database: `.venv/bin/python -c "import sqlite3;c=sqlite3.connect('/tmp/etl-walk/warehouse.db');print(c.execute('SELECT * FROM dq_results LIMIT 7').fetchall())"`.
6. Run `--inject-defect stale` and compare the freshness row with the clean run.
7. Start the MCP-style server and send it `initialize`, `tools/list` and a
   `tools/call` for `sql_query` by pasting one JSON object per line.

## 2. Questions to answer from the code

1. Why does the transform quarantine **all** versions of a conflicting key
   instead of keeping the first one? Which test proves the consequence?
2. `telemetry.normalize` raises on a conflicting duplicate, but this pipeline
   does not. When would each behaviour be the right choice?
3. Which partition does a play that arrives the day after its game land in,
   and which check measures how often that happens?
4. The freshness check only considers rows with `ingested_at <= as_of`. What
   would go wrong if it used every row?
5. Why does `row_count_anomaly` return `skipped` for the first partition rather
   than `pass`?
6. `sql_tool` has four independent safeguards. For each one, give a query that
   only that safeguard would stop.
7. Why is `WITH t AS (SELECT 1) DELETE FROM dim_team` accepted by
   `validate_select` but still rejected? Which layer rejects it?
8. In the MCP-style server, which failures become JSON-RPC errors and which
   become `isError: true` tool results? Why distinguish them?
9. What does `EXPLAIN QUERY PLAN` show before and after the covering index, and
   why does the report avoid claiming a speed-up?
10. Which numbers in `AnalyticsTests` would change if the moving average used
    `RANGE` instead of `ROWS`?
11. In `viewing_day_over_day`, a date with no viewing rows disappears and `LAG`
    compares with the previous date that has data. How would a calendar (date
    dimension) CTE change the result, and which test would need new values?
12. Why does `longest_session_per_game` order by `session_id` after
    `watch_seconds`? What would `RANK` return instead of `ROW_NUMBER` in
    `RowNumberAndLagTests.test_longest_session_is_deterministic_on_ties`?

## 3. Change exercises

Each change should come with a new failing-then-passing test in
`tests/test_sports_etl.py`.

1. **New check.** Add `team_total_reconciliation`: count games whose box-score
   team total differs from play-by-play team points. Add a defect that triggers it.
2. **Slowly changing dimension.** Make `dim_player` type 2 (valid_from/valid_to)
   so a mid-season team transfer keeps history. Update the joins in
   `analytics.py`.
3. **Incremental load.** Add a `--partition` option that loads and checks one
   date only. Prove that other partitions are untouched.
4. **Quarantine table.** Persist rejected records (not only counts) into an
   `etl_quarantine` table with the raw payload and reason.
5. **Second query plan.** Pick the slowest-looking analytics query, add an index,
   and extend `compare_index_plans` to report both plans.
6. **MCP resource.** Add a read-only `resources/list` and `resources/read`
   pair that serves `REPORT.md`, with tests for unknown URIs.
7. **Agent task suite.** Write five warehouse questions with known numeric
   answers and score a real local model with `run_warehouse_agent`. Record the
   raw outputs and failures, and add the results as a new report. Do not change
   the thresholds after seeing the results.
8. **Scale experiment.** Run `--days 60`, then measure load and check time.
   Report the hardware and keep the result separate from the synthetic
   correctness claims.
9. **Argument validation.** Make `--days 0` an argparse usage error (exit code
   2) instead of an uncaught `ValueError`, and update
   `CommandLineTests.test_invalid_arguments` accordingly.
10. **Late-arrival defect.** Add a defect to `defects.py` that makes
    `late_arrival_rate` fail, so every check has a failing case.

## 4. Self-check

- Can you redraw the star schema and name every key and constraint?
- Can you explain every row of a `REPORT.md` without looking at the code?
- Can you break the pipeline on purpose and predict which checks fail?

## 5. Log event warehouse

Walkthrough:

1. Run `.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-walk` twice
   and compare the `inserted` value in the two outputs.
2. Follow one `-M` record and one `-X` record from the raw files through
   `etl.record_problem` into `etl_rejected`.
3. Run each `--inject-defect` choice and match it to the failing row in
   `REPORT.md`.

Questions:

1. Why is the source a property of the input file and not an event field?
2. What would happen to a load if `screen` passed conflicting ids to
   `telemetry.normalize`?
3. Why does freshness take the stalest feed instead of the newest event overall?
4. Batch order does not change which events are stored in
   `LoadTests.test_out_of_order_overlapping_batches_reach_the_same_state`. Give a
   case where batch order does change the stored row.
5. Why does the `metric` tool accept a name rather than SQL text?

Change exercises (each with a new test in `tests/test_log_warehouse.py`):

1. Persist check results by run and add a metric showing failures per date.
2. Add a third feed and make `silent_source` selectable per feed.
3. Make an invalid `--as-of` fail before any data is loaded.
4. Fill missing calendar dates in `daily_events_by_source` with zero rows, using
   a recursive CTE.

## 6. pandas analysis and supervised detector

Walkthrough:

1. Run `.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-walk` and
   open `REPORT.md`. Match each table to the function in `pandas_analysis.py`
   that produced it.
2. Open `/tmp/pandas-walk/telemetry_warehouse.db` and compare
   `SELECT COUNT(*) ... GROUP BY actor` with the `n_events` column from
   `build_features`. Follow `reconcile_with_sql`.
3. Read `max_window_count` and work through the half-open window by hand for
   timestamps `[0, 120]` and `[0, 119]`.
4. Trace one actor from `make_dataset` through `load_events_to_warehouse`,
   `read_events` and `build_features` to its row in the feature table.

Questions:

1. Why are the labels merged after the features are built, with
   `validate='one_to_one'`?
2. Why is the model chosen with average precision but the threshold with F1?
3. What would change if the threshold were chosen on the test split? Which
   function enforces the order used instead?
4. `check_split_integrity` checks actors and time ranges. Which leak does each
   check prevent?
5. Why does the majority baseline have ROC-AUC 0.5, and why is it still useful?
6. Which scenario's errors are expected, and why can no feature remove them?
7. How do the supervised model and the IsolationForest protocol differ in what
   they see during fitting?

Change exercises (each with a new test in `tests/test_pandas_analysis.py`):

1. Add a feature for distinct resources per actor and show its permutation
   importance in the report.
2. Add `gradient_boosting` to `candidate_models` and check that selection still
   happens on validation only.
3. Repeat the experiment over several seeds and report the spread of test F1.
4. Add a per-day aggregate (events per kind per date) with `pivot_table` and
   cross-check it with a SQL `GROUP BY`.
5. Report calibration of the selected model on validation and test.

## 7. LLM enrichment and validation pipeline

Walkthrough:

1. Run `.venv/bin/python -m portfolio.llm_quality --out /tmp/llm-walk --episodes 40`
   and open `REPORT.md` and `enrichment.json`. Match each outcome count to the
   branch of `enrich_actor` that produced it.
2. Run it again with `--fault-every 5` and then with `--persistent-faults`.
   Compare `rejection_codes`, `calls` and `coverage`, and trace one faulty actor
   through `RuleFixtureLM.generate` and `validate_response`.
3. Call `validate_response` by hand with the replies in
   `tests/test_llm_quality.py::ValidateTests` and note which check fires first.
4. Run with `--max-calls 10` and `--min-confidence 0.8` and explain the
   `skipped` and `abstain_reasons` fields.

Questions:

1. Why does the pipeline check cited values against the pandas feature table
   instead of trusting the reply?
2. Why are abstained actors left out of the precision and recall figures?
3. What does a retry add to the prompt, and why is the number of attempts bounded?
4. Which fields of an event can reach the prompt? What protects the prompt from
   an actor id that contains instructions?
5. What would the report show if the model were wrong but internally consistent
   and cited correct numbers?
6. Which interface would a hosted or local model need to implement to replace
   `RuleFixtureLM`?

Change exercises (each with a new test in `tests/test_llm_quality.py`):

1. Add a `reason` text field to the reply schema with a length limit and a
   check that it only mentions features listed in `evidence`.
2. Add a second validation stage that compares the accepted label with the
   deterministic rules in `portfolio.telemetry` and reports disagreements.
3. Write per-actor results to a warehouse table and check them with a SQL query.
4. Add a fault type that returns an out-of-range confidence and show its code.
5. Report coverage by scenario using the `scenario` field of the labels.

## 8. Findings and recommendations

Walkthrough:

1. Run `.venv/bin/python -m portfolio.pandas_analysis --out /tmp/insight-walk` and open the
   "Findings and recommendations" section of `REPORT.md`. Match every data-driven sentence to the key of
   `summary.json` it was built from. The closing seed-repeat recommendation has no source key because it is fixed template text.
2. Read `flagged_by_scenario` and compare its counts with `test.tp` and `test.fp` in the summary.
3. Call `insights` by hand with the dictionaries in `tests/test_pandas_insights.py` and change
   one number at a time to see which sentence appears or disappears.

Questions:

1. Why does `insights` raise `KeyError` on an incomplete summary instead of skipping the sentence?
2. Why is the "repeat over several seeds" recommendation always present?
3. For `benign`, what does `flagged` mean, and why does the same function count detections for
   attack scenarios?
4. Which statements in the report are measurements and which are template text?

Change exercises (each with a new test in `tests/test_pandas_insights.py`):

1. Add a finding that names the validation threshold and the number of test actors above it.
2. Add a recommendation that depends on the gap between validation and test average precision.
3. Render the per-scenario table (actors, flagged, rate) in `REPORT.md` with `DataFrame.to_markdown`
   replaced by a hand-written formatter, so no new dependency is needed.
4. Compare findings across two seeds and report only the statements that hold for both.

## 9. Hyperparameter search and cross-validation

Walkthrough:

1. Run `.venv/bin/python -m portfolio.model_selection --out /tmp/selection-walk --train-episodes 60 --validation-episodes 40 --test-episodes 60 --folds 3`
   and open `REPORT.md`. Match each row of the configuration table to a `GRID` entry.
2. Read `tune` and mark the three places where data is used: train (fit and cross-validation), validation
   (selection and threshold) and test (one scoring call).
3. Read `TuneTests.test_test_labels_do_not_influence_selection_or_threshold` and explain why reversing the test labels
   leaves the trials unchanged but changes the test metrics.
4. Run with `--folds 1` and with `--folds 50` and compare the usage errors.

Questions:

1. Why is cross-validation run on the train split only, and what would leak if it included validation rows?
2. Why does selection use validation average precision while the cross-validation mean only breaks ties?
3. What does a large positive `cv_minus_validation_average_precision` suggest, and what does it not prove?
4. The folds are shuffled, not time-ordered. Which later split protects against temporal leakage instead?
5. Five configurations were compared on a small validation split. In which direction does that bias the selected
   validation score?

Change exercises (each with a new test in `tests/test_model_selection.py`):

1. Add a `C` value or a `max_depth` value to `GRID` and show how the number of trials in the report changes.
2. Replace `cross_val_score` with `cross_validate` to also report cross-validated ROC-AUC per configuration.
3. Repeat `run` over three seeds and report the spread of test F1 for the selected configuration.
4. Add a calibration comparison (`CalibratedClassifierCV`) for the selected model on validation only.
5. Add a nested comparison that keeps one configuration fixed and measures how often validation selection picks a
   different winner across seeds.

## 10. Statistical uncertainty of detector comparisons

Walkthrough:

1. Run `.venv/bin/python -m portfolio.uncertainty --out /tmp/uncertainty-walk --train-episodes 60 --validation-episodes 40 --test-episodes 60 --draws 500`
   and open `REPORT.md`. Match each interval table to `bootstrap_intervals` and `wilson_intervals`.
2. Work through `Y` and `PRED` in `tests/test_uncertainty.py` by hand: derive tp, fp, fn, tn and the four rates.
3. Derive the p-value of `test_mcnemar_matches_the_exact_binomial_by_hand` (7 against 1 discordant actors) from the
   binomial distribution.
4. Run the command with `--draws 200` and `--draws 5000` and compare how much the interval endpoints move.

Questions:

1. Why is the actor, not the event, the resampling unit?
2. Why does the paired bootstrap resample the same actors for both detectors instead of two independent samples?
3. Why is an interval resample with no predicted positive counted as undefined for precision rather than as 0?
4. Which sources of variance are missing from these intervals (training, threshold choice, generator seed)?
5. Why does `verdict` return `mixed` when the interval excludes 0 but the McNemar test does not?
6. Why is no multiple-comparison correction applied, and what would change if ten detectors were compared?

Change exercises (each with a new test in `tests/test_uncertainty.py`):

1. Add a bootstrap interval for ROC-AUC and show it in the report.
2. Repeat `run` over several generator seeds and report the spread of the F1 difference next to the bootstrap interval.
3. Add a permutation test of the F1 difference and compare its p-value with the McNemar p-value.
4. Add a Holm correction for the comparison of several detectors and test it on hand-computed p-values.
5. Add a stratified bootstrap that keeps the number of positive actors fixed in every resample and compare interval widths.
