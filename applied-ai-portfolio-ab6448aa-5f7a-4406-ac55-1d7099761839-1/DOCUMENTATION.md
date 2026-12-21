# Technical documentation

This is the entry point for the current project version. Software validation and research measurements have separate scopes; a passed test is not a measured model-quality improvement.

## Guides

- [CODE_MAP.md](CODE_MAP.md)
- [EXERCISES.md](EXERCISES.md)
- [UPSTREAM.md](UPSTREAM.md)

## Current validation and revised technical records

- [Validation](VALIDATION.md)
- [docs/application-ab6448aa.md](docs/application-ab6448aa.md)
- [docs/application-e1dafd88.md](docs/application-e1dafd88.md)

## Research evidence and history

[Earlier measurements, supporting reports and validation history](HISTORY.md) remain available with their original scope and dates. Retained historical outcomes were not necessarily rerun by the current software validation.

## Role-specific context

[Historical employer and opening mappings](EMPLOYER_CONTEXT.md)

## Index reconciliation

This file is the maintained index. It links both extension guides: [docs/application-ab6448aa.md](docs/application-ab6448aa.md) (log warehouse and sports ETL) and [docs/application-e1dafd88.md](docs/application-e1dafd88.md) (pandas analysis, LLM-output validation and model selection).

Validation records:

- [VALIDATION.md](VALIDATION.md) is the earlier 2026-12-08 record for the log warehouse run.
- The runner's validation of 2026-12-18 for the pandas extension is recorded in the runner's execution manifest; a runner-generated validation copy with a `verified-` infix may be present, and its name changes with every generation. The record lists three commands, each with exit code 0: the full test command (`.venv/bin/python -m unittest discover -s tests -v`; 222 tests passed), the build (`.venv/bin/python -m compileall -q portfolio tests`) and the `portfolio.pandas_analysis` smoke command with `--train-episodes 60 --validation-episodes 40 --test-episodes 60`. The printed output of the smoke run is not quoted here. The one-seed synthetic data makes it a pipeline check, not evidence of generalisation.
- The `portfolio.uncertainty`, `portfolio.model_selection` and `portfolio.llm_quality` smoke commands are not in any recorded validation. Their behaviour is covered by unit tests only, and no printed output of any of them is stated in this documentation.
- Publishing onto a remote revision that has advanced beyond the pinned source commit is a separate merge step that was not performed here. After it, re-run the install, test, build and smoke commands listed in [docs/application-e1dafd88.md](docs/application-e1dafd88.md#run).

Runner-generated copies with a `verified-` infix may exist next to the maintained documents. They are produced by the runner, are not edited by hand, and their names change with every generation. The runner-added "Current version" section at the end of this file links to one such copy.

## Validation record update (2026-12-18)

This note restates, and agrees with, the description of the 2026-12-18 smoke command and test count in
"Index reconciliation" above. The runner's manifest records exit code 0 for all three commands:
the full test command (222 tests passed), the build, and the smoke command
`.venv/bin/python -m portfolio.pandas_analysis --out /tmp/pandas-smoke --train-episodes 60 --validation-episodes 40 --test-episodes 60`.
The `portfolio.uncertainty`, `portfolio.model_selection` and `portfolio.llm_quality` smoke commands
are not part of that record and are covered by unit tests only. No printed value of the smoke run is
quoted; one seed of small synthetic data checks that the pipeline runs end to end and is not evidence of
generalisation. See "Verification record" in [docs/application-e1dafd88.md](docs/application-e1dafd88.md#verification-record).

## Current version

The current version of this document is [DOCUMENTATION.verified-966e1743f182.md](DOCUMENTATION.verified-966e1743f182.md).
