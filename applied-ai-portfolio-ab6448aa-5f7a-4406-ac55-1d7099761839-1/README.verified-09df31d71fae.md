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
- [pandas analysis and supervised detector](#pandas-analysis-and-supervised-detector):
  synthetic telemetry loaded into the warehouse and read with
  `pandas.read_sql_query`, per-actor features, scikit-learn classifiers with
  model and threshold chosen on validation only, cross-validated model
  selection, bootstrap/Wilson/McNemar uncertainty estimates, and a validation
  step for LLM outputs tested with scripted models.
- Agent evaluation, a durable job service, model efficiency and security
  telemetry projects, with saved reports under `results/`.

Technologies in the data pipelines: Python, SQL, SQLite, pandas, NumPy,
scikit-learn, JSON-RPC 2.0, SVG and `unittest`.

Scoped results, on synthetic data in a local CPU run. Current tree: the test
suite passed 222 tests on 2026-12-18, the build
succeeded, and the `portfolio.pandas_analysis` smoke run exited 0 (one seed of
small synthetic data; a pipeline check, not evidence of generalisation). Earlier
log warehouse record ([VALIDATION.md](VALIDATION.md), earlier tree): 98 tests
passed and the default log warehouse run accepted and inserted 319 events with
no failed checks or integrity problems. These results do not measure
performance, scale or production behaviour.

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

## pandas analysis and supervised detector

`portfolio/pandas_analysis.py` loads the telemetry lab's synthetic events into the
log warehouse star schema, reads them back with `pandas.read_sql_query`, builds a
per-actor feature table (`groupby`, `pivot_table`, `merge`), and trains scikit-learn
`Pipeline` classifiers (logistic regression, random forest). The model and the
decision threshold are chosen on the validation split, the test split is scored
once, and the result is compared with a majority baseline and the existing
IsolationForest protocol. SQL and pandas per-actor counts are reconciled, and the
run exits non-zero on a data-quality or integrity problem.

Setup and run (Python 3.11+; `requirements-analysis.txt` adds pandas):

```sh
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9,<3"
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke
```

The command writes `REPORT.md`, `summary.json` and `telemetry_warehouse.db` to
`--out`. Data is synthetic; scores are generated by the run and are not recorded
here. Design, requirement mapping and limits:
[docs/application-e1dafd88.md](docs/application-e1dafd88.md).

## LLM enrichment and validation pipeline

`portfolio/llm_quality.py` adds a language-model step over the same warehouse
actors. For each actor it builds a prompt from the pandas feature table, asks a
model for a label with cited feature values, and accepts the reply only if it
passes strict checks: JSON schema, enum values, numeric bounds, the requested
actor and cited values that equal the computed features. Rejected replies are
retried with the rejection code and then abstained; a total call budget skips
the remaining actors. The command line and the tests use `RuleFixtureLM`, a
scripted rule-based model with optional injected faults, so the run measures the
validation logic and not the quality of a real model. Any object with
`generate(messages, seed, max_tokens)` can replace it.

Setup and run (Python 3.11+; reuses `requirements-analysis.txt` for pandas):

```sh
python3 -m venv .venv
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.9,<3"
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.llm_quality --out /tmp/llm-smoke --episodes 40 --fault-every 5
```

The command writes `REPORT.md`, `summary.json`, `enrichment.json` and
`enrichment_warehouse.db` to `--out`, prints one JSON line with the outcome
counts, and exits 1 on a data-quality problem or 2 on invalid arguments. Options:
`--persistent-faults`, `--max-attempts`, `--min-confidence`, `--max-calls`.
Details, rejection codes and limits:
[docs/application-e1dafd88.md](docs/application-e1dafd88.md).

## Findings and recommendations report

The pandas analysis report also ends with a "Findings and recommendations" section.
`flagged_by_scenario` counts detections per generator scenario and false positives on
benign actors, and `insights` turns the numbers of the run into findings and
recommendations (model against the baselines, missed scenarios, integrity status).
Run the same command as above; the section is written to `REPORT.md` and
`summary.json` under `--out`:

```sh
.venv/bin/python -m unittest tests.test_pandas_insights -v
.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke
```

The text is template-based on one seed of synthetic data. Details and limits:
[docs/application-e1dafd88.md](docs/application-e1dafd88.md#findings-and-recommendations-step).

## Documentation and validation map

The table below states which file is the latest validation record and which are earlier records or guides.

| Purpose | File |
| --- | --- |
| Documentation index (authoritative) | [DOCUMENTATION.md](DOCUMENTATION.md) |
| Validation record of the current tree (2026-12-18: unit tests, build and the `portfolio.pandas_analysis` smoke run, each exit code 0; 222 tests passed) | Summary in [docs/application-e1dafd88.md](docs/application-e1dafd88.md) ("Verification record"); see also "Current validation status" at the end of this README |
| `portfolio.uncertainty`, `portfolio.llm_quality` and `portfolio.model_selection` smoke runs | not part of any recorded validation; covered by unit tests only (see [docs/application-e1dafd88.md](docs/application-e1dafd88.md)) |
| Earlier validation record (2026-12-08) | [VALIDATION.md](VALIDATION.md) |
| Generated snapshot copies | Runner-generated copies with a `verified-` infix are not maintained by hand and their names change with every generation. The maintained documents are the files listed in this table and in [DOCUMENTATION.md](DOCUMENTATION.md). |
| Log warehouse and sports ETL guide | [docs/application-ab6448aa.md](docs/application-ab6448aa.md) |
| pandas analysis and LLM enrichment guide | [docs/application-e1dafd88.md](docs/application-e1dafd88.md) |

## Generated snapshot copies

Runner-generated copies with a `verified-` infix are not maintained by hand and their names change with every generation. The maintained documents are `README.md`, `DOCUMENTATION.md`, `CODE_MAP.md`, `EXERCISES.md`, `HISTORY.md`, `VALIDATION.md` and the extension guides under `docs/`. Such copies are not maintained by hand and should be regenerated rather than edited.

The '98 tests' and '319 events' figures near the top of this README belong to the earlier log warehouse verification recorded in [VALIDATION.md](VALIDATION.md) (2026-12-08); the 2026-12-18 validation of this extension is described in "Validation record for this extension (current)" at the end of this README. The authoritative run instructions are the commands in the setup blocks above. Publishing this extension onto a remote that has advanced beyond the pinned source commit is a separate merge step that is not performed here; after merging, re-run the test, build and smoke commands.
The 2026-12-18 validation record (tests, build and the `portfolio.pandas_analysis` smoke run, each exit code 0; 222 tests passed) is given in the "Verification record" of [docs/application-e1dafd88.md](docs/application-e1dafd88.md). [VALIDATION.md](VALIDATION.md) is the earlier 2026-12-08 record.


## Maintained documents

The maintained documents are:

- [DOCUMENTATION.md](DOCUMENTATION.md): documentation index
- [HISTORY.md](HISTORY.md): index of the original project reports
- [README.md](README.md): this overview
- [docs/application-e1dafd88.md](docs/application-e1dafd88.md): guide and verification record for the pandas and LLM-validation extension

The earlier dangling fragment in the snapshot section has been replaced by a complete sentence that points to the verification record in docs/application-e1dafd88.md. [VALIDATION.md](VALIDATION.md) is the earlier 2026-12-08 record.

Verified run path for the pandas and scikit-learn extension (Python 3.11+):

```sh
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q portfolio tests
.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60
```

The smoke command exits 0 on a clean run and prints one JSON line with the selected model and the test metrics. This correction changes documentation only; nothing was run for it. The merge onto a remote revision that has advanced beyond the pinned source commit is still pending, and the commands above should be re-run after it.
The 2026-12-18 validation (tests, build and the `portfolio.pandas_analysis` smoke run, each exit 0; 222 tests passed; see "Validation record for this extension (current)") is given in the "Verification record" of [docs/application-e1dafd88.md](docs/application-e1dafd88.md). [VALIDATION.md](VALIDATION.md) is the earlier 2026-12-08 record.


## Snapshot files and validation figures

The maintained documents are `README.md`, `DOCUMENTATION.md`, `CODE_MAP.md`, `EXERCISES.md`, `HISTORY.md`, `VALIDATION.md` and [docs/application-e1dafd88.md](docs/application-e1dafd88.md). Runner-generated `verified-` copies are not maintained by hand and their names change with every generation.

The 2026-12-18 validation (see "Validation record for this extension (current)") recorded a test suite with 222 tests passed, a build with exit code 0 and a `portfolio.pandas_analysis` smoke run with exit code 0. The printed output of that run is not quoted here; one seed of small synthetic data shows that the pipeline runs end to end, not that it generalises. See the "Verification record" in the extension guide. The merge onto an advanced remote revision is still pending. This section changes documentation only; no command was run for it.


## Hyperparameter search and cross-validation

`portfolio/model_selection.py` extends the pandas analysis with a small grid over logistic regression and
gradient boosting. Each configuration is cross-validated on the train split (stratified folds, average precision),
scored on validation, and one configuration is selected on validation only. The threshold is also chosen on
validation, the test split is scored once, and the result is compared with the majority baseline and the existing
IsolationForest protocol. Data is synthetic.

```sh
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest tests.test_model_selection -v
.venv/bin/python -m portfolio.model_selection --out /tmp/selection-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60 --folds 3
```

The command writes `REPORT.md`, `summary.json` and `model_selection_warehouse.db` to `--out` and exits 1 on an
integrity problem or 2 on invalid arguments. Design and limits:
[docs/application-e1dafd88.md](docs/application-e1dafd88.md#hyperparameter-search-and-cross-validation-portfoliomodel_selectionpy).

## Current validation status

The runner's validation record (2026-12-18, whole tree including `portfolio/model_selection.py`) lists three commands, each with
exit code 0: the full test command (222 tests passed), the build, and the smoke command
`.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60`
(one seed of small synthetic data; it shows the pipeline runs end to end and is not evidence of generalisation). The record is the runner's execution manifest; a runner-generated validation copy with a `verified-` infix may be linked at the end of this README, and its name changes with every generation.

The latest record (2026-12-18) uses the `portfolio.pandas_analysis` smoke command. The `portfolio.uncertainty`, `portfolio.model_selection` and `portfolio.llm_quality` smoke commands are not part of that record; they are covered by unit
tests only, and no printed output of any of the three is stated here. Details and limits are in
[docs/application-e1dafd88.md](docs/application-e1dafd88.md#verification-record).


## Statistical uncertainty of detector comparisons

`portfolio/uncertainty.py` quantifies how much of a score difference between two detectors can be sampling error. On
the telemetry lab's synthetic test split it compares the supervised scikit-learn detector with the existing
IsolationForest protocol using Wilson and percentile-bootstrap 95% intervals (precision, recall, F1, false-positive
rate), a paired bootstrap of the F1 difference over actors, an exact McNemar test and a verdict that is `supported`
only when the interval and the test agree. It reuses the pandas feature table, the validation-only threshold rule and
the warehouse round trip of the earlier modules.

Setup and run (Python 3.11+; `requirements-analysis.txt` adds pandas):

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-analysis.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q portfolio tests
.venv/bin/python -m portfolio.uncertainty --out /tmp/uncertainty-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60 --draws 500
```

The command writes `REPORT.md`, `summary.json` and `model_selection_warehouse.db` to `--out`, prints one JSON line,
and exits 1 on an integrity problem or 2 on invalid arguments. The statistics functions run with NumPy and SciPy
only; the pipeline tests skip when pandas is missing. Data is synthetic and one seed per split is used; the intervals
do not include training or seed variance. The `portfolio.uncertainty` smoke command is not part of the runner's validation record of 2026-12-18; the module is covered by the unit tests in the full test run. No printed value of it (difference, interval, p-value or verdict) is stated here; run the command to see them. The intervals use one seed of small synthetic data and exclude training and seed variance, so they are not evidence that the supervised model generalises. Design, requirement mapping and limits:
[docs/application-e1dafd88.md](docs/application-e1dafd88.md#statistical-uncertainty-of-detector-comparisons-portfoliouncertaintypy).

## Validation record for this extension (current)

This section is the current statement of the 2026-12-18 validation and takes precedence over
the earlier validation notes in this README, which describe the same run less precisely.

The runner's manifest lists three commands, each with exit code 0:

| Step | Command | Recorded result |
|---|---|---|
| Tests | `.venv/bin/python -m unittest discover -s tests -v` | exit 0; 222 tests passed (whole suite), validated on 2026-12-18 |
| Build | `.venv/bin/python -m compileall -q portfolio tests` | exit 0 |
| Smoke | `.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60` | exit 0 |

The `portfolio.uncertainty`, `portfolio.model_selection` and `portfolio.llm_quality` smoke
commands were not the recorded smoke command; their modules are covered by the unit tests in
the 222-test run, and none of their printed values is stated in this repository. The smoke run
uses one seed of small synthetic data. It shows that the pipeline runs end to end and does not
show generalisation or real detection; the printed JSON line is not reproduced here, so run the
command to see the values for a checkout. The 98-test and 319-event figures near the top of this
README belong to the earlier log warehouse record in [VALIDATION.md](VALIDATION.md). Details:
"Verification record" in [docs/application-e1dafd88.md](docs/application-e1dafd88.md).
