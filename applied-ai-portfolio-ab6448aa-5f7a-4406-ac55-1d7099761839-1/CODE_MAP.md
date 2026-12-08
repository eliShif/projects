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
