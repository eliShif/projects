# Applied AI Portfolio

Python projects for building and checking data and AI workflows. The data
pipelines address a common problem: events from several sources arrive with
duplicates, invalid records and out-of-order batches, and must be loaded into a
queryable model that can be checked before its metrics are used.

- [Log event warehouse](#log-event-warehouse): JSONL and CSV ingestion with
  rejection reasons, idempotent loading into an SQLite star schema, five daily
  SQL quality checks, three metric queries, a report with an SVG chart and
  read-only MCP-style tools.
- [Sports event ETL](#sports-event-etl-extension): partition UPSERT loading,
  seven daily quality checks, a read-only SQL tool and a bounded agent loop
  tested with scripted models.
- Agent evaluation, a durable job service, model efficiency and security
  telemetry projects, with saved reports under `results/`.

Technologies in the data pipelines: Python, SQL, SQLite, JSON-RPC 2.0, SVG and
`unittest`.

Scoped results for the pipelines, on synthetic data in a local CPU run: the
repository test suite passed (98 tests), and the default log warehouse run
accepted and inserted 319 events with no failed checks or integrity problems.
These results do not measure performance, scale or production behaviour.

## Original portfolio projects

Five runnable, AI-assisted portfolio projects, selected **per Microsoft opening**.
These are new personal projects, not employment history, a publication, or claims
of prior production deployment. Run records distinguish real models, synthetic
datasets, unit-test fixtures and unexecuted infrastructure integrations.

| Opening | Project 1 | Project 2 |
|---|---|---|
| 200062584 - Data Science: LLMs and agents | `agent_eval` - controlled LLM/agent experiments | `reliable_service` - retrieval, failure recovery and traceable AI workflows |
| 200047371 - Software Engineering: AI | `reliable_service` - typed HTTP API, durable jobs and observability | `agent_eval` - tools, retrieval, quality gates and regression evaluation |
| 200062523 - Data Science: efficient models | `edge_vision` - training, distillation and INT8 vision inference | `small_lm` - language-model quality, latency, memory and quantization |
| 200028527 - Security Research | `telemetry` - detection engineering and evaluation | `reliable_service` security-triage adaptation - bounded evidence retrieval and auditable investigations |

See `docs/coverage.md` for requirement-by-requirement coverage and limitations.
Project guides, executable entry points and saved results are linked below. The
test suite covers queue/HTTP correctness, statistics, detection invariants,
retrieval safety and adapter gradients. Vision/LM performance uses actual runs.

| Project | Guide | Evidence |
|---|---|---|
| Agent Evaluation & Adaptation | [Typed-agent design](docs/evidence-agent.md) | [Held-out typed-agent evaluation](results/evidence_agent_test/REPORT.md), [original baseline](results/agent_eval/REPORT.md), [fine-tuning](results/adapter_tuning/REPORT.md) |
| Reliable Research Service | [Guide](docs/operations.md) | [Real-model HTTP acceptance](results/service/acceptance.json) |
| Edge Vision Lab | [Guide](docs/edge-vision.md) | [Three-seed results](results/edge_vision/REPORT.md) |
| Small-LM Efficiency Lab | [Guide](docs/small-lm.md) | [Measured tradeoffs](results/small_lm/REPORT.md) |
| Security Telemetry Lab | [Guide](docs/security-telemetry.md) | [Held-out detection results](results/telemetry/REPORT.md) |

**Readiness:** local prototypes and experiments run. The original small-model
agent failed its usefulness bar; a new typed agent separates planning from
evidence execution (see `docs/evidence-agent.md`). Hosted-model integration has contract tests only:
no API credential was available, so no frontier-model score is claimed. KQL and cloud deployment remain unverified. The 43-test suite also passed in [GitHub Actions](https://github.com/eliShif/applied-ai-portfolio/actions/runs/39810558301) on 22 October 2026. See the coverage matrix.

## Current agent iteration

Versioned evidence, dimensional checks, safe abstention and schema-constrained
Qwen3-4B CPU inference. [Design and reproduction](docs/evidence-agent.md).
Original negative results are retained alongside the new experiment.

The completed held-out synthetic suite has 48 questions and two repetitions per
system (96 outputs each). The typed agent scores **88/96 (91.7%)** with expected
evidence, versus **42/96 (43.8%)** for text RAG using the same Qwen3-4B model.
Correct abstention is 36/36 versus 18/36; no malformed outputs occurred.
This passes the predeclared suite gate, not a general-purpose or production gate.
See [full results](results/evidence_agent_test/REPORT.md) and
[failure analysis](docs/evidence-failure-analysis.md).

## Reproduce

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

## Scope

This repository was built with AI assistance at the repository owner's direction.
The code and measured outcomes are portfolio evidence. A source listing does not
prove a person's independent mastery; interview preparation should include running,
modifying and explaining the experiments and their limitations.

No third-party model weights are committed. Dataset and model provenance is in
the project documentation. Synthetic research cases and telemetry are authored
specifically for this repository and are not real customer or attack data.

## Sports Event ETL extension

`portfolio/sports_etl/` adds a synthetic multi-source event pipeline: JSONL and
CSV sources with injected defects, validation with rejection reasons, an SQLite
star schema with idempotent partition UPSERTs, seven daily data-quality checks
in SQL, CTE/window-function analytics with an `EXPLAIN QUERY PLAN` comparison,
a Markdown/SVG report, a read-only `sql_query` tool used by a bounded agent
loop, and an MCP-style JSON-RPC stdio server. No new dependency is added.

Setup and run (Python 3.11+):

```sh
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9,<3"
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.sports_etl --out /tmp/etl-smoke
.venv/bin/python -m portfolio.sports_etl.mcp_server --db /tmp/etl-smoke/warehouse.db
```

The ETL command writes `REPORT.md`, `summary.json`, `watch_hours.svg` and
`warehouse.db` to `--out` and exits non-zero when a check fails
(`--inject-defect row_drop` demonstrates this). Data is synthetic and small; no
distributed-system, production-scale or official-MCP-SDK claim is made. Design,
tests and limits: [docs/application-ab6448aa.md](docs/application-ab6448aa.md).
Navigation: [CODE_MAP.md](CODE_MAP.md). Learning tasks: [EXERCISES.md](EXERCISES.md).

Reports produced by the ETL command: `top_scorers` (`RANK`),
`team_points_moving_average` (`AVG ... ROWS BETWEEN`), `viewing_by_device`
(`SUM() OVER`), `game_engagement` (multi-join), `viewing_day_over_day` (`LAG`)
and `longest_session_per_game` (`ROW_NUMBER`). Source attribution:
[UPSTREAM.md](UPSTREAM.md).

## Log event warehouse

`portfolio/log_warehouse/` loads synthetic JSONL and CSV log events, validated
with the telemetry lab's `validate_event`/`normalize`, into an SQLite star schema
(event facts with actor, source and date dimensions). It runs five daily SQL
quality checks, three metric queries, a report with an SVG chart, and an
MCP-style server with read-only check, metric and data-dictionary retrieval tools.

Setup and run (Python 3.11+):

```sh
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9,<3"
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.log_warehouse --out /tmp/log-smoke
.venv/bin/python -m portfolio.log_warehouse.mcp_server --db /tmp/log-smoke/log_warehouse.db
```

The command exits non-zero when a check or integrity condition fails. Data is
synthetic and small. Details and limits:
[docs/application-ab6448aa.md](docs/application-ab6448aa.md#log-event-warehouse-portfoliolog_warehouse).
