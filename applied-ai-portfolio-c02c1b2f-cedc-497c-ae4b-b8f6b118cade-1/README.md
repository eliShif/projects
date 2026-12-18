# applied-ai-portfolio

Event data from several sources arrives with duplicates, invalid records and out-of-order batches. It has to be loaded into a queryable model and checked before any metric or model score derived from it is trusted. On top of that, a classifier built from such data needs a leak-free evaluation protocol. Language-model output used in a data-quality step needs strict validation before it is accepted.

## What it does

Python data-science and ML-validation project on synthetic telemetry. It loads events into an SQLite star-schema warehouse, reads them into pandas with read_sql_query, and builds per-actor features (pivot_table, groupby, join, NumPy window feature). It trains scikit-learn classifiers with model and threshold chosen on validation only and test scored once against a majority baseline and an IsolationForest. It also provides stratified cross-validated selection, Wilson, bootstrap and McNemar uncertainty estimates, SQL-to-pandas reconciliation, data-quality and split-leakage checks, and an LLM-output validation step with bounded retries and abstention, tested with scripted models only. The unit tests, build and finite smoke run passed in the worker validation. Data is small and synthetic; no real LLM was used.

1) Load synthetic telemetry events into an SQLite star-schema warehouse and read them into pandas with read_sql_query. 2) Build per-actor features with pandas (pivot_table, groupby/agg, join) and a NumPy sliding-window feature. 3) Train scikit-learn classifiers where the model and threshold are chosen on validation only and test is scored once against a majority baseline and an IsolationForest. 4) Add stratified cross-validated model selection plus Wilson, bootstrap and McNemar uncertainty estimates. 5) Reconcile SQL and pandas counts and check data quality and split leakage. 6) Validate language-model replies (schema, cited values, bounded retries, abstention, call budget), tested with scripted models only. 7) Produce a findings-and-recommendations report.

## Solution and technologies

Telemetry generator -> log-warehouse screening and idempotent load (SQLite star schema: fact_event with actor, source and date dimensions) -> pandas read_events (a SQL join over fact and dimension tables) -> split-integrity and data-quality checks -> per-actor feature table (pivot_table, groupby/agg, join, NumPy max_window_count) -> labels merged one_to_one after the features exist -> SQL/pandas reconciliation (GROUP BY counts compared with pandas counts). The supervised experiment fits logistic regression and random-forest Pipelines on train, selects the model by validation average precision, picks the F1 threshold on validation only, and scores test once. It is compared with a DummyClassifier majority baseline and an IsolationForest, and permutation importance is reported. A separate module (model_selection) runs a StratifiedKFold grid over logistic regression and gradient boosting, with selection on validation only. The uncertainty module adds Wilson and percentile-bootstrap intervals over actors, a paired F1-difference bootstrap, an exact McNemar test and a verdict that is 'supported' only when the interval and the test agree. The llm_quality module builds prompts from numeric features only, accepts a reply only if it passes schema, enum, bounds, actor-echo and cited-value checks, retries with the rejection code, then abstains. It enforces a total call budget and uses scripted rule-based fixture models with injected faults. insights and render write template-based findings into REPORT.md and summary.json. The CLIs use exit codes 0 (clean), 1 (integrity problem) and 2 (invalid arguments).

Python · pandas · NumPy · scikit-learn · SQL · SQLite · unittest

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

Current tree, validated on 2026-12-18: the full unit-test suite passed (222 passed, 0 failed), the build (compileall) succeeded, and the finite pandas_analysis smoke run exited 0 (train/validation/test episodes 60/40/60). Observed smoke output: selected model logistic_regression, test F1 1.0, test ROC-AUC 1.0, no integrity problems. The saved smoke report (160 actors, 4040 event rows, no data-quality problems, 0 SQL/pandas count mismatches) lists on the held-out test split: supervised logistic regression precision, recall and F1 of 100%/100%/1.000 with ROC-AUC 1.000; IsolationForest (existing protocol) precision 52.63%, recall 66.67%, F1 0.588, false-positive rate 20.00%, ROC-AUC 0.849; majority baseline F1 0.000. Both candidate models had validation average precision 1.000. Method: one seed per split, thresholds chosen on validation only, test scored once, synthetic generator data. The perfect supervised score reflects how separable the generator's scenarios are for hand-designed features, not general detection quality; there is no repeated-seed variance estimate. The uncertainty, model_selection and llm_quality modules are implemented and checked by unit tests, but their command-line smoke runs were not executed in this validation, so no experimental figure from them is reported. Earlier experiments inherited in the repository (agent evaluation, adapter tuning, edge vision, small-LM efficiency, telemetry rules vs IsolationForest) keep their own unchanged reports, listed in HISTORY.md, and are not part of this component's measured results.

## Scope and limitations

All data is synthetic, small and from a seeded generator; scores do not measure real attack detection, scale, latency or production behaviour.

One seed per split and a single test scoring; no repeated-seed variance estimate. The threshold is chosen on a small validation split.

Features are hand-designed from the same scenario families that generate the labels, so supervised scores are optimistic for unseen behaviour; authorized-maintenance episodes are deliberately ambiguous.

The LLM-validation step was run only with scripted rule-based fixture models; no real or hosted language model was used, so it shows validation and abstention logic, not model quality. Cited-value checks show a number matches the feature table, not that the reasoning is correct.

The command-line smoke runs of portfolio.uncertainty, portfolio.model_selection and portfolio.llm_quality were not executed in the recorded validation; they are covered by unit tests only, and the intervals exclude training and seed variance.

The findings text is template-based on one seed of data.

The pandas-free test-skip path was not observed (pandas was installed).

Merging onto a remote revision that has advanced beyond the pinned source commit is a separate step that was not performed; install, test, build and smoke commands should be re-run after it.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

[Role-specific project mappings](EMPLOYER_CONTEXT.md) are documented separately.
