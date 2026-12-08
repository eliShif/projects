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
