# applied-ai-portfolio

Events from several sources arrive with duplicates, invalid records, conflicting versions and out-of-order batches. They must be loaded into a queryable model and checked before their metrics are used.

## What it does

Python and SQLite pipelines that load synthetic multi-source events into star-schema warehouses, with rejection tracking, idempotent loading, SQL data-quality checks, window-function metrics, SVG reports and read-only MCP-style tools.

- Ingest JSONL and CSV events and record why records are rejected.
- Load an SQLite star schema so that reloading the same data does not change it.
- Run SQL data-quality checks by date and fail the command when a check fails.
- Compute metrics with SQL window functions and publish readable reports with SVG charts.
- Expose checks and queries through read-only, MCP-style tools.

## Solution and technologies

Two local Python and SQLite pipelines over synthetic data.

- **Log event warehouse** (`portfolio/log_warehouse/`): JSONL and CSV sources are screened, using the repository's telemetry validation, and loaded into event facts with actor, source and date dimensions plus a rejection table. Five daily SQL checks and three metric queries feed a Markdown report, `summary.json` and an SVG chart. An MCP-style server offers quality-check, named-metric and data-dictionary retrieval tools.
- **Sports event ETL** (`portfolio/sports_etl/`): play-by-play, box-score and viewing sources are validated and loaded by partition with UPSERT into a star schema. It adds seven daily checks, six analytics reports, a guarded read-only SQL tool, a bounded agent loop and an MCP-style server.

Both servers implement a JSON-RPC 2.0 subset over stdio.

Python · SQL · SQLite (sqlite3) · Star schema DDL · ETL (JSONL, CSV) · Window functions and CTEs · JSON-RPC 2.0 over stdio (MCP-style subset) · SVG · unittest

## Quick start

Python 3.11+; CPU supported. Install PyTorch's CPU wheel separately if desired.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m portfolio.edge_vision --out results/edge_vision
python -m portfolio.telemetry --out results/telemetry
python -m portfolio.download_model
python -m portfolio.agent_eval --model-path /path/to/SmolLM2-135M-Instruct --out results/agent_eval
python -m portfolio.small_lm --model-path /path/to/SmolLM2-135M-Instruct --out results/small_lm
python -m portfolio.adapter_tuning --model-path models/SmolLM2-135M-Instruct
python -m portfolio.acceptance --model-path models/SmolLM2-135M-Instruct
```

The first two experiments work offline. LLM experiments require actual local
model weights; they **fail** when weights are absent rather than fabricate scores.
Never submit personal CVs, credentials or private company data to this repository.

## Results

- The default log warehouse run on synthetic data accepted and inserted 319 events, with no failed checks and no integrity problems.
- Tests cover repeated and out-of-order loading, rollback of a failed batch, rejection of later changes to a stored event, and quality checks that fail on injected defects.
- Tests cover rejection of writes, multiple statements and runaway queries by the read-only SQL tool. The agent loop is tested with scripted models.
- Reports from other experiments in the repository are indexed in `HISTORY.md`.

## Scope and limitations

Synthetic, small, single-process data; no distributed processing, production operation, scheduling or deployment automation.

Query-plan comparisons show plan shape only; no performance gain is measured.

The MCP-style servers implement a protocol subset without the official SDK and have not been exercised with a third-party client.

No language model was run against the warehouses; the agent loop is tested with scripted models.

Check thresholds are illustrative values for the generators.

No injected defect makes the sports pipeline's late-arrival check fail.

In the log warehouse, a rejected record with a missing or invalid timestamp is counted at ingestion but not by the daily missing-value check.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

[Role-specific project mappings](EMPLOYER_CONTEXT.md) are documented separately.
