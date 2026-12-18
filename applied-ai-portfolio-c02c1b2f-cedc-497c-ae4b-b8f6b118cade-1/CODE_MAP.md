# Code Map

Python package `portfolio/` with CLI entry points (`python -m portfolio.<module>`),
unit tests in `tests/`, saved run records in `results/` and guides in `docs/`.

## Existing modules (base commit f06d214)

| Path | Role |
|---|---|
| `portfolio/common.py` | Wilson interval, clustered paired bootstrap, `sha256_json`, `write_json`, `provenance` |
| `portfolio/retrieval.py` | `Document`, TF-IDF `Retriever`, AST-restricted `calculate` |
| `portfolio/agent_eval.py` | Direct / retrieval / bounded tool-agent comparison; `parse_action`, `numeric_answer`, `run_case` |
| `portfolio/local_lm.py`, `gguf_lm.py`, `providers.py` | Local Transformers, GGUF and hosted model interfaces |
| `portfolio/evidence_agent.py`, `evidence_eval.py`, `research_cases.py` | Typed evidence agent, its evaluation and synthetic cases |
| `portfolio/adapter_tuning.py` | LoRA adapters on a frozen base model |
| `portfolio/reliable_service.py`, `acceptance.py` | HTTP + SQLite durable job service and its acceptance scenario |
| `portfolio/telemetry.py` | Synthetic security telemetry: `validate_event`, `normalize`, rules, baseline |
| `portfolio/edge_vision.py`, `small_lm.py` | Model-efficiency experiments |
| `queries/detections.kql` | Reference KQL translations (not executed) |
| `tests/test_*.py` | Unit and contract tests for the modules above |

## Sports ETL extension (`portfolio/sports_etl/`)

Data flow:

```
generator.generate --> raw/*.jsonl, raw/*.csv, raw/reference.json (+ manifest)
        |
transform.extract_and_transform --> TransformResult(accepted, rejected, duplicates_removed)
        |
warehouse.load_all --> dim_team, dim_player, dim_game, fact_play_events,
        |              fact_player_box, fact_viewing, etl_partitions, etl_rejections
        |
quality.run_quality_checks --> dq_results        defects.inject (optional corruption)
        |
analytics.run_analytics / compare_index_plans --> report.render_markdown + SVG
        |
sql_tool.sql_query --> warehouse_agent.run_warehouse_agent / mcp_server.WarehouseMCPServer
```

| Path | Key symbols | Notes |
|---|---|---|
| `__main__.py` | `main` | CLI; exit code 1 on failed checks or integrity problems |
| `pipeline.py` | `run`, `manifest_mismatches`, `mcp_self_check`, `LIMITATIONS` | Orchestration; loads twice to verify idempotency |
| `generator.py` | `build_reference`, `generate` | Seeded sources; manifest of injected defects and expected counts |
| `transform.py` | `RecordError`, `Reference`, `read_jsonl`, `read_csv`, `validate_play`, `validate_box`, `validate_viewing`, `transform` | Reasons: malformed, missing, unexpected, type, value, reference, conflict |
| `warehouse.py` | `DDL`, `DIM_SPECS`, `FACT_SPECS`, `SCHEMA_DOC`, `load_partition`, `upsert_dimension`, `load_all` | Partition replace = delete missing keys + UPSERT, one transaction |
| `quality.py` | SQL constants, `THRESHOLDS`, `run_quality_checks`, `persist_results` | Seven checks; `skipped` only when no baseline exists |
| `defects.py` | `DEFECTS`, `inject` | Each defect declares the exact checks it must fail |
| `analytics.py` | `QUERIES`, `run_analytics`, `explain`, `compare_index_plans` | CTEs, `RANK`, moving average, `SUM() OVER` shares, `LAG` day-over-day, `ROW_NUMBER` longest session |
| `report.py` | `render_markdown`, `watch_hours_chart` | No plotting dependency |
| `sql_tool.py` | `validate_select`, `open_read_only`, `sql_query`, `QueryRejected` | Lexical gate + `mode=ro` + authorizer + step budget + row cap |
| `warehouse_agent.py` | `parse_warehouse_action`, `run_warehouse_agent`, `quality_report` | Same loop contract as `agent_eval.run_case` |
| `mcp_server.py` | `TOOLS`, `validate_arguments`, `WarehouseMCPServer`, `main` | JSON-RPC 2.0 over stdio; tool errors returned with `isError` |

Tests: `tests/test_sports_etl.py` (generator/transform, warehouse, quality,
analytics fixture, `ROW_NUMBER`/`LAG` reports, SQL tool, agent loop, MCP
server incl. subprocess, CLI).

Run order for reading the code: `__main__.main` -> `pipeline.run` ->
`generator.generate` -> `transform.extract_and_transform` ->
`warehouse.load_all` -> `quality.run_quality_checks` ->
`analytics.run_analytics` -> `report.render_markdown`.

Further detail: `docs/application-ab6448aa.md`. Learning tasks: `EXERCISES.md`.

## Log event warehouse (`portfolio/log_warehouse/`)

```
sources.generate --> raw/app_events.jsonl, raw/gateway_events.csv
sources.read_sources --> etl.screen (telemetry.validate_event / normalize)
etl.load --> fact_event, dim_actor, dim_source, dim_date, etl_rejected
checks.run_checks, metrics.run_metric --> pipeline.render, summary.json, SVG
mcp_server.LogWarehouseMCPServer (extends sports_etl WarehouseMCPServer)
```

| Path | Key symbols |
|---|---|
| `sources.py` | `generate`, `read_jsonl`, `read_csv`, `read_sources` |
| `etl.py` | `DDL`, `Batch`, `record_problem`, `screen`, `create_schema`, `load` |
| `checks.py` | `run_checks`, `THRESHOLDS`, `inject_defect` |
| `metrics.py` | `METRICS`, `run_metric`, `compare_index_plans` |
| `mcp_server.py` | `DICTIONARY`, `TOOLS`, `LogWarehouseMCPServer` |
| `pipeline.py`, `__main__.py` | `run`, `render`, `tool_self_check`, CLI exit codes |

Tests: `tests/test_log_warehouse.py`.

## pandas analysis and supervised detector (`portfolio/pandas_analysis.py`)

```
telemetry.make_dataset --> load_events_to_warehouse (log_warehouse.etl.screen/load)
read_events (read_sql_query) --> check_split_integrity, data_quality
build_features --> reconcile_with_sql, attach_labels
supervised_experiment, isolation_forest_baseline --> render --> summary.json, REPORT.md
```

| Symbol | Role |
|---|---|
| `load_events_to_warehouse`, `read_events`, `reconcile_with_sql` | SQLite round trip and SQL/pandas count check |
| `data_quality`, `check_split_integrity` | Row-level quality summary; actor and time disjointness of splits |
| `max_window_count`, `build_features` | NumPy window count; per-actor feature table |
| `attach_labels` | `merge(validate='one_to_one')`; unlabeled actors raise |
| `candidate_models`, `select_threshold`, `evaluate`, `supervised_experiment` | Pipelines, validation-only selection, test scoring, majority baseline, permutation importance |
| `isolation_forest_baseline` | Existing unsupervised protocol on the same splits |
| `run`, `main`, `render` | Orchestration, CLI (exit 0/1/2), Markdown report |

Tests: `tests/test_pandas_analysis.py`. Dependency: `requirements-analysis.txt`
(pandas). Design and limits: `docs/application-e1dafd88.md`.

## LLM enrichment and validation (`portfolio/llm_quality.py`)

```
pandas_analysis (load, read_events, data_quality, build_features, attach_labels)
  --> run_enrichment --> enrich_actor --> build_messages --> lm.generate
                                      --> validate_response (ResponseRejected codes)
  --> summarize --> render --> summary.json, enrichment.json, REPORT.md
```

| Symbol | Role |
|---|---|
| `validate_response`, `ResponseRejected` | Strict parse of one reply: schema, enums, bounds, actor echo, cited values against the feature table |
| `system_prompt`, `build_messages` | Prompt with numeric features only; actor data framed as untrusted |
| `enrich_actor` | Bounded retries with the rejection code, abstention, low-confidence cut-off, call-budget skip, unsafe actor ids |
| `run_enrichment`, `summarize` | Loop over actors with a total call budget; status counts, rejection codes, agreement with ground truth for accepted actors only |
| `RuleFixtureLM` | Scripted rule-based model with injected faults (`FAULTS`) used by the CLI and tests |
| `run`, `main`, `render` | Orchestration, CLI (exit 0/1/2), Markdown report |

Tests: `tests/test_llm_quality.py`. Design and limits: `docs/application-e1dafd88.md`.

## Findings and recommendations (`portfolio/pandas_analysis.py`)

```
supervised_experiment --> flagged_by_scenario (test_by_scenario)
run --> insights(summary) --> summary.json["insights"] --> render "Findings and recommendations"
```

| Symbol | Role |
|---|---|
| `flagged_by_scenario` | `groupby` over the `scenario` label: actors and flagged count per scenario (detections for attacks, false positives for `benign`) |
| `insights` | Findings and recommendations built from numbers present in the summary, plus a fixed closing recommendation to repeat over several seeds (template text, not data-driven) |

Tests: `tests/test_pandas_insights.py`. Design and limits: `docs/application-e1dafd88.md`.

## Number handling in reply validation (`portfolio/llm_quality.py`)

`_number` accepts only finite, float-representable JSON numbers. Integer literals too large for a float
(`OverflowError` in `float(value)`) are treated as non-numbers, so `validate_response` rejects them with code
`schema` and `enrich_actor` retries and abstains. Tests: `ValidateTests` and `EnrichActorTests` in
`tests/test_llm_quality.py` (the `huge_integer` cases).

## Hyperparameter search and cross-validation (`portfolio/model_selection.py`)

```
pandas_analysis (load_events_to_warehouse, read_events, build_features, attach_labels, check_split_integrity)
  --> prepare --> tune --> cv_average_precision (train only) --> validation selection --> select_threshold
  --> one test scoring + majority baseline; isolation_forest_baseline --> render --> summary.json, REPORT.md
```

| Symbol | Role |
|---|---|
| `GRID`, `build_model` | Configurations of logistic regression and gradient boosting as scikit-learn `Pipeline`s; wrong parameter sets raise |
| `cv_average_precision` | Seeded stratified k-fold average precision on the train split; guards for fold count and class sizes |
| `tune` | Trials with CV and validation scores, validation-only selection and threshold, single test scoring |
| `prepare`, `run`, `main`, `render` | Warehouse round trip and integrity problems, orchestration, CLI (exit 0/1/2), Markdown report |

Tests: `tests/test_model_selection.py`. Dependency: `requirements-analysis.txt` (pandas). Design and limits:
`docs/application-e1dafd88.md`.

## Statistical uncertainty (`portfolio/uncertainty.py`)

```
model_selection.prepare (warehouse round trip, feature table, integrity problems)
  --> fit_selected (pandas_analysis.candidate_models + select_threshold)   isolation_scores (telemetry protocol)
  --> predictions --> compare --> wilson_intervals, bootstrap_intervals, paired_f1_difference, mcnemar_exact, verdict
  --> render --> summary.json, REPORT.md
```

| Symbol | Role |
|---|---|
| `predictions` | `score >= threshold` as 0/1; rejects empty or non-finite scores |
| `wilson_intervals` | Wilson 95% intervals for precision, recall, false-positive rate (`None` for an empty denominator) |
| `bootstrap_intervals` | Percentile bootstrap over actors for `RATES`; undefined resamples counted, not zero-filled |
| `paired_f1_difference` | Bootstrap of `F1(a) - F1(b)` on the same resampled actors |
| `mcnemar_exact` | Exact binomial test on the actors where exactly one detector is correct |
| `verdict` | `supported`, `mixed` or `not_distinguishable` from the interval and the test together |
| `compare` | All of the above for two prediction vectors |
| `fit_selected`, `isolation_scores` | Test scores of the validation-selected supervised model and of the IsolationForest protocol |
| `run`, `main`, `render` | Orchestration, CLI (exit 0/1/2), Markdown report |

Tests: `tests/test_uncertainty.py` (statistics tests need NumPy and SciPy only; pipeline and CLI tests need pandas).
Design and limits: `docs/application-e1dafd88.md`.
