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

## Current verified documentation (this version)

- [README.md](README.verified-09df31d71fae.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-b420fbf95a62.md)
