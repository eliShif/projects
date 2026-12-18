# Sports Event ETL and Warehouse Tools (extension)

This extension adds a data-engineering track to the portfolio: a multi-source
event pipeline that loads an SQLite star schema, runs daily data-quality checks
in SQL, produces a metrics report, and exposes the warehouse to the existing
bounded-agent pattern and to an MCP-style JSON-RPC tool server.

The base source is commit `f06d214375d45572c92dae6e7229d5f1d652f05b` of
https://github.com/eliShif/applied-ai-portfolio (attribution in `UPSTREAM.md`).
Code changes are additive: existing modules, original tests and saved results
are unchanged, and `.gitignore` keeps its original patterns with extra ignore
patterns. Documentation changes are also additive:

- `README.md` keeps every original line, including the project table, the
  original Scope paragraph and the original CI sentence. A general overview and
  an "Original portfolio projects" heading are added below the title, and two
  sections, "Sports Event ETL extension" and "Log event warehouse", are appended
  at the end. The first appended section links to this document, `CODE_MAP.md`,
  `EXERCISES.md` and `UPSTREAM.md`.
- `docs/coverage.md`, `docs/operations.md` and every other original document
  are unchanged. No revised copies of original documents are added; the
  extension is described in the `README.md` additions, in this file and in the
  new files listed under "Added files".
- Three navigation and record files are added at the repository root:
  `DOCUMENTATION.md` (documentation index that links the README, this
  document, `CODE_MAP.md`, `EXERCISES.md`, `UPSTREAM.md` and the files below),
  `HISTORY.md` (index of the original project reports, linked without changes
  to their content) and `VALIDATION.md` (commands, exit codes and output
  SHA-256 values recorded by the verification runner).

All data is **synthetic** and produced by a seeded generator. Team, player and
game identifiers are fictional.

## Setup and run

Python 3.11 or newer.

```sh
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9,<3"
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.sports_etl --out /tmp/etl-smoke
.venv/bin/python -m portfolio.sports_etl --out /tmp/etl-defect --inject-defect row_drop
```

The last command exits with code 1 on purpose: it corrupts the newest
partition after loading, and the `row_count_anomaly` check fails.

The ETL package uses only the Python standard library (`sqlite3`, `csv`,
`json`) plus `portfolio.common`. The agent module reuses
`agent_eval.numeric_answer` and `retrieval.calculate`, which import NumPy,
scikit-learn and the local model wrapper, so the repository requirements are
installed as usual. No new dependency is added.

Outputs written to `--out`:

| File | Content |
|---|---|
| `raw/play_by_play.jsonl`, `raw/player_box.csv`, `raw/viewing.jsonl`, `raw/reference.json` | Generated sources with injected defects |
| `warehouse.db` | Star schema, `etl_partitions`, `etl_rejections`, `dq_results` |
| `summary.json` | Machine-readable run record (counts, rejections, checks, analytics, plans) |
| `REPORT.md`, `watch_hours.svg` | Metrics report and one bar chart |

Exit code `0` means four things: no check failed, the second load changed
nothing, the transform counts matched the generator manifest and the tool
self-check behaved as specified. A check without a baseline, such as
`row_count_anomaly` on the first partition, is recorded as `skipped`. Any other
outcome gives `1`.

MCP-style server over stdio (newline-delimited JSON-RPC 2.0):

```sh
.venv/bin/python -m portfolio.sports_etl.mcp_server --db /tmp/etl-smoke/warehouse.db
```

Send `initialize`, then `notifications/initialized`, `tools/list` and
`tools/call` messages, one JSON object per line. The server stops at end of
input.

## Pipeline stages

1. **Generate** (`generator.py`). Three sources per day (play-by-play JSONL,
   box-score CSV, viewing-session JSONL) plus reference data. Deliberate
   defects: exact re-deliveries, conflicting duplicates, missing fields, wrong
   types, invalid values, unknown references, malformed lines, late arrivals and
   null viewer regions. The returned manifest records the exact injected counts.
2. **Extract and transform** (`transform.py`). Strict per-record validation
   with a rejection reason, following the `telemetry.validate_event` and
   `normalize` design. Exact duplicates are dropped. Every version of a
   conflicting key is quarantined, so the accepted set does not depend on
   arrival order.
3. **Load** (`warehouse.py`). DDL with primary keys, foreign keys and CHECK
   constraints. Each `(table, game_date)` partition is replaced exactly in one
   transaction using `INSERT ... ON CONFLICT DO UPDATE` plus deletion of keys
   missing from the batch. Late events go to their game-date partition. The
   pipeline loads twice and records whether the second load changed anything.
4. **Daily checks** (`quality.py`). Seven SQL checks per partition: viewer-region
   null rate, natural-key duplicates, referential integrity, freshness lag,
   row-count anomaly against the trailing median, box-score versus play-by-play
   reconciliation, and late-arrival rate. Results are stored in `dq_results`.
5. **Analytics** (`analytics.py`). Six named reports built from CTEs, joins,
   `GROUP BY` and window functions: `RANK`, a 3-game moving average with
   `ROWS BETWEEN`, share-of-day with `SUM() OVER`, day-over-day change with
   `LAG`, and the longest session per game with `ROW_NUMBER`. It also compares
   `EXPLAIN QUERY PLAN` output before and after a covering index.
6. **Report** (`report.py`). Markdown tables and an SVG chart with no plotting
   dependency.
7. **Tools** (`sql_tool.py`, `warehouse_agent.py`, `mcp_server.py`). A read-only
   `sql_query` tool (single SELECT/WITH statement, no comments, `mode=ro`,
   `query_only`, SQLite authorizer allowlist, VM-step budget, row cap), a
   bounded agent loop that follows `agent_eval.run_case`, and an MCP-style
   server with `initialize`, `ping`, `tools/list` and `tools/call`.

## Capability mapping

| Capability area | Implementation | Tests (`tests/test_sports_etl.py`) |
|---|---|---|
| SQL: DDL, joins, CTEs, `GROUP BY`, window functions | `portfolio/sports_etl/warehouse.py`, `analytics.py`, `quality.py` | `AnalyticsTests`, `RowNumberAndLagTests`, `QualityTests`, `WarehouseTests` |
| Query-plan inspection (structural only) | `analytics.compare_index_plans`, `analytics.explain` | `AnalyticsTests.test_index_changes_plan_from_scan_to_search`, `test_explain_is_not_served_from_stale_statement_cache` |
| Data modelling and ETL | Star schema in `warehouse.py`; `transform.py`; `pipeline.py` | `GeneratorAndTransformTests`, `WarehouseTests` |
| Multi-source event ingestion | `generator.py`, `transform.py` (JSONL and CSV readers) | `GeneratorAndTransformTests` |
| Daily data-quality monitoring | `quality.py`, `defects.py`, CLI exit code | `QualityTests`, `CommandLineTests` |
| Metrics reporting and a chart | `report.py`, `pipeline.py` | `CommandLineTests` |
| Agents, tool use and MCP concepts | `sql_tool.py`, `warehouse_agent.py`, `mcp_server.py` | `SqlToolTests`, `WarehouseAgentTests`, `MCPServerTests`, `RowNumberAndLagTests` |
| Python scripting | Whole package | All of the above |

## Test design

- Analytics values are checked against a hand-computed three-game fixture:
  ranks with ties, a 3-row moving average, device shares, home/away margins,
  `LAG` differences (with `NULL` for the first date) and `ROW_NUMBER`
  tie-breaking by `session_id` after an extra tied session is inserted.
- Rejection counts are compared with the generator manifest, not with
  themselves.
- Each defect in `defects.py` must fail exactly its expected set of checks,
  while no check fails on the clean partitions (`row_count_anomaly` on the
  first partition is `skipped` because it has no baseline).
- Loading twice must leave every fact table, dimension and `etl_partitions`
  row identical. A reload after corruption must restore the partition.
- The SQL tool must reject writes, multiple statements, PRAGMA/ATTACH,
  comments, `WITH ... DELETE` and `WITH ... UPDATE`, `load_extension`, runaway
  recursion and invalid row limits, while allowing semicolons inside string
  literals.
- The MCP-style server is tested in-process and through a real stdio
  subprocess, including parse errors, lifecycle ordering, unknown tools and
  argument-schema errors.

The runner's command record is described under "Verification record" below.

Defect coverage: `defects.py` declares six defects, which together target six
of the seven checks. No defect targets `late_arrival_rate`. That check runs on
every clean partition, where it is not expected to fail, and no test makes it
fail.

## Observed failure: plan inspection and the statement cache

An earlier run of the test suite in the build environment failed in
`AnalyticsTests.test_index_changes_plan_from_scan_to_search`. On the second
call to `compare_index_plans`, the "before" plan still reported
`idx_play_date_player`, although the index had just been dropped. Python's
`sqlite3` module caches prepared statements by SQL text, and an
`EXPLAIN QUERY PLAN` program is not re-validated against the schema cookie
when it is stepped, so the cached plan from the indexed state was returned.

`analytics.explain` now reads `PRAGMA schema_version` and embeds it in a SQL
comment inside the EXPLAIN statement. Every schema change therefore yields a
new statement text and a freshly prepared plan. The regression test
`AnalyticsTests.test_explain_is_not_served_from_stale_statement_cache`
creates the index, explains, drops it, explains again and expects a full scan,
then repeats `compare_index_plans` twice.

## Limitations

- Synthetic data only, a few thousand rows, single process. No claim is made
  about distributed processing, Spark/Hadoop, MPP or NoSQL systems, production
  warehouse operations, or real sports data.
- The index comparison shows plan shape only. No latency gain is claimed.
- Thresholds are illustrative defaults for this generator.
- The `viewing_day_over_day` report has no date dimension, so a date without
  viewing rows produces no row rather than a zero row. `LAG` then compares with
  the previous date that has data.
- The MCP-style server implements a JSON-RPC 2.0 subset without the official
  SDK and has not been exercised with a third-party MCP client.
- The warehouse agent is exercised with scripted fixture models. No language
  model was run against the warehouse, so no answer-quality figure exists.
- No deployment automation is included. The existing CI workflow picks up the
  new tests through `unittest discover` but does not run the ETL smoke command.
- The CLI checks `--inject-defect` choices through argparse, but an
  out-of-range `--days` value (for example `--days 0`) is rejected by the
  generator with an uncaught `ValueError` rather than an argparse usage error.
  `CommandLineTests.test_invalid_arguments` asserts this current behaviour.
- Existing repository limitations remain in force (see `README.md`,
  `docs/coverage.md` and the per-project reports), including unexecuted KQL,
  unrun hosted-model comparisons and the recorded negative results.

## Verification record

The commands, exit codes and output SHA-256 values recorded by the
verification runner are kept in `VALIDATION.md`. Durations, warnings and run
identifiers are not repeated here; they belong to the runner's own output, and a
fresh run of the commands below is the authoritative check of the current state.

- Tests: `.venv/bin/python -m unittest discover -s tests -v` (the 43 base tests
  plus `tests/test_sports_etl.py` and `tests/test_log_warehouse.py`).
- Build: `.venv/bin/python -m compileall -q portfolio tests`.
- Documented run: `.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-smoke`.

The `portfolio.sports_etl` command is not one of the recorded commands. Its
command-line path is exercised by `CommandLineTests` in
`tests/test_sports_etl.py`.

A successful run shows that the code runs and the tests pass on synthetic
data. It does not measure performance, scale or production behaviour.

## Baseline test record

The base commit has no separate saved baseline command beyond its CI workflow.
`.github/workflows/checks.yml` runs `python -m unittest discover -s tests -v`
and `python -m portfolio.telemetry --out /tmp/telemetry-check`. The saved
baseline output for the unit tests is `results/tests.txt` (43 tests, `OK`).
`results/ci.json` records a GitHub Actions run with 43 tests and conclusion
`success`; its `tested_commit` is `e0bc1d389f23a8bc84aec077d24e558125d94107`,
not the base commit `f06d214`, so it is a record for an earlier commit.

The declared test command for this extension uses the same discovery as the CI
workflow, so it reruns the 43 base tests together with
`tests/test_sports_etl.py` and `tests/test_log_warehouse.py`. To run only the
extension tests:
`.venv/bin/python -m unittest tests.test_sports_etl tests.test_log_warehouse -v`.

## Added files

- Code: `portfolio/sports_etl/` (`__init__.py`, `__main__.py`, `generator.py`,
  `transform.py`, `warehouse.py`, `quality.py`, `defects.py`, `analytics.py`,
  `report.py`, `sql_tool.py`, `warehouse_agent.py`, `mcp_server.py`,
  `pipeline.py`) and `portfolio/log_warehouse/` (`__init__.py`, `__main__.py`,
  `sources.py`, `etl.py`, `checks.py`, `metrics.py`, `mcp_server.py`,
  `pipeline.py`).
- Tests: `tests/test_sports_etl.py`, `tests/test_log_warehouse.py`.
- Documentation: this file, `CODE_MAP.md`, `EXERCISES.md`,
  `EMPLOYER_CONTEXT.md` (role-to-project mapping table copied; the original
  table remains unchanged in `README.md`), `DOCUMENTATION.md` (documentation
  index), `HISTORY.md` (index of original project reports) and `VALIDATION.md`
  (verification-runner record).
- `README.md` additions (original lines unchanged): the overview and heading
  below the title, and the "Sports Event ETL extension" and "Log event
  warehouse" sections at the end.

The extension is intended to be published as a separate extension of the base
repository, not as an in-place replacement of it.

## Log event warehouse (`portfolio/log_warehouse/`)

A second pipeline loads authentication and workload log events, in the schema of
the existing telemetry lab, into its own SQLite star schema. Its tests are in
`tests/test_log_warehouse.py`, and its default run is the documented run
recorded in `VALIDATION.md`.

### Setup and run

Uses the same environment as above (Python 3.11+, `requirements.txt`, no new
dependency).

```sh
.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-smoke
.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-smoke --inject-defect silent_source
.venv/bin/python -m portfolio.log_warehouse.mcp_server --db /tmp/log-smoke/log_warehouse.db
```

The second command exits with code 1 on purpose. It checks a corrupted copy
(`defect_copy.db`); `log_warehouse.db` itself is not modified by the defect.
Exit code 2 means invalid arguments. `--as-of YYYY-MM-DDTHH:MM:SSZ` sets the
reference time for the latest partition (default: 06:00 UTC the following day).

Outputs in `--out`: `raw/app_events.jsonl`, `raw/gateway_events.csv`,
`log_warehouse.db`, `summary.json`, `REPORT.md`, `daily_events.svg`.

### Data model

| Table | Grain and keys |
|---|---|
| `fact_event` | One row per event id; foreign keys to actor, source and date |
| `dim_actor` | One row per account |
| `dim_source` | One row per registered feed (`app_jsonl`, `gateway_csv`) |
| `dim_date` | One row per UTC calendar date |
| `etl_rejected` | One row per distinct rejected payload, source and reason (hash and line number, no raw payload) |

### Behaviour

- Validation and de-duplication reuse `telemetry.validate_event` and
  `telemetry.normalize`. Because `normalize` stops on a conflicting duplicate,
  `etl.screen` first records invalid records and every version of a conflicting
  id, then normalizes the remainder.
- Loading is idempotent and accepts late or out-of-order batches. A later batch
  that changes a stored event is rejected and the stored row is kept. An event
  delivered by both feeds is attributed to its first delivery.
- Five SQL checks per date: natural-key duplicates, referential integrity,
  missing-value rate, volume against the trailing median (`skipped` for the
  first date) and freshness of the stalest feed.
- Three named metrics use joins, CTEs, `LAG`, `ROW_NUMBER`, `SUM() OVER` and a
  moving average. An index is compared by `EXPLAIN QUERY PLAN`.
- The MCP-style server offers three read-only tools: `quality_checks`, `metric`
  (closed list of names) and `search_dictionary`, which retrieves data
  dictionary passages with the existing TF-IDF `Retriever`. It returns passages
  only; no answer is generated.

### Changes to the earlier tool server

`sports_etl/mcp_server.py` now exposes its tool list, server information and
instructions as class attributes so the log server can reuse the JSON-RPC
handling, and supports `enum` in argument schemas. Two failure paths were
corrected: a non-string tool name raised `TypeError`, and a database without the
expected tables raised `sqlite3.OperationalError`, in both cases ending the
server loop. They now return an invalid-parameters error and an `isError` result.
Regression:
`tests/test_log_warehouse.py::ToolServerTests.test_database_failures_are_tool_errors_in_both_servers`.

### Limitations

- Synthetic events only, a few hundred rows, one process.
- Checks run on demand. There is no scheduler, live monitoring, distributed
  collection or deployment automation.
- Query plans are compared by shape; no performance claim is made.
- Check thresholds are illustrative values for this generator. With `--days 1`
  there is no volume baseline, so `volume_drop` is not detected.
- The server is a protocol subset without the official MCP SDK, not exercised
  with a third-party client, and no language model is run against it.

## Undecodable JSON input

The JSON-lines readers in both pipelines and the tool-server input loop caught
only `json.JSONDecodeError`. An integer literal longer than the interpreter's
digit limit raises a plain `ValueError`, so a single such line stopped the whole
ingestion or the server loop. This was found by code review. The three handlers
now also catch `ValueError` and `RecursionError`: the line is recorded as
`malformed_record`, or answered with a JSON-RPC parse error, and processing
continues. Regression: `tests/test_log_warehouse.py::UndecodableInputTests`.

## Earlier verification (2026-12-08, log warehouse tree)

An earlier verification run on CPU, recorded in `VALIDATION.md`, completed these commands with exit code 0:

- `.venv/bin/python -m unittest discover -s tests -v`: 98 tests, `OK`,
  including `UndecodableInputTests`.
- `.venv/bin/python -m compileall -q portfolio tests`.
- `.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-smoke`: 319 events
  accepted and inserted, no failed checks, no integrity problems.

The standalone `portfolio.sports_etl` command was not part of this run; its
command-line path is exercised by the tests. A general overview was also added
at the top of `README.md`, keeping the original lines.

One further limit of the log warehouse checks: a rejected record with a missing
or invalid timestamp has no event date, so the daily missing-value check does
not count it. It appears only in the ingestion rejection counts.
