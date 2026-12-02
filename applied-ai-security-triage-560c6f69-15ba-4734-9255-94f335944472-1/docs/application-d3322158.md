# Threat model and failure taxonomy for the triage workflow

This note extends the Applied AI Security Triage project with a written research
document and an executable register. It adds new code, test and documentation
files and changes no existing source module, test or result file. Markdown was
edited as follows: this note and `docs/POLICY_MEMO.md` are new files; sections
were appended to `README.md`, `CODE_MAP.md`, `EXERCISES.md`, `DOCUMENTATION.md`
and `HISTORY.md`; and wording, table formatting, technology wording and
validation-status statements in the extension's own sections were corrected after
review. Lines belonging to the original project documents were not reworded. The
register lives in
[portfolio/threat_model.py](../portfolio/threat_model.py) and is checked by
[tests_security/test_threat_model.py](../tests_security/test_threat_model.py).

## Scope and what this is not

The subject is one application pattern: a planner (reference rule, linear policy
or a language model) reads untrusted alert notes and event strings, and a
read-only evidence executor turns its choice into a cited finding or an
abstention. The questions are how that pattern can end in a wrong or
unsupported result, which controls already exist, and what evidence each control
has.

Explicit limits of this document:

- It is not a model of cyber-capable model harm. It does not analyse what a
  strong offensive-capable model could do.
- It is not a taxonomy of dangerous AI capabilities. The taxonomy below covers
  failure modes and mitigations of this one workflow.
- Abstention is not a refusal policy. The executor abstains when an evidence
  contract is unmet (for example `incomplete_collection`); it makes no decision
  about which prompts a model should decline. This section covers the threat model
  only; a bounded request-policy proposal for structured agent requests is described
  in the last section of this note and is not a policy for model prompts.
- No general prompt-injection resistance is claimed. Hostile-note and invalid-plan
  checks cover the boundaries listed here only.
- Replay does not authenticate historical inference; hashes are integrity checks,
  not signatures.
- The data are synthetic data and shared templates across splits, with a single
  seed and a small held-out set.

## Failure-mode taxonomy

| Code | Name | Description |
|---|---|---|
| F1 | scope_leakage | Evidence from another actor or outside the alert window reaches a finding. |
| F2 | untrusted_text_authority | Free text (alert note, event strings) is treated as an instruction or finding. |
| F3 | unsupported_negative | A finding or no-finding is asserted although the collection is incomplete or the policy is absent. |
| F4 | plan_escape | The planner selects an operation, field or citation outside the closed contract. |
| F5 | evidence_aliasing | A backend alters the evidence snapshot the executor later relies on. |
| F6 | ambiguous_encoding | Duplicate keys, non-finite numbers, deep nesting or oversize text change the meaning of an input. |
| F7 | evidence_inflation | Duplicate or conflicting events inflate a count or hide a conflict. |
| F8 | model_input_drift | Weights, tokenizer or configuration change after the protocol was frozen. |

## Mitigation taxonomy

Each mitigation has a kind: **prevent** removes the path, **fail_closed**
rejects or abstains when a condition is unmet, **detect** makes a change
observable later.

| Code | Name | Kind | Implementation |
|---|---|---|---|
| M1 | exact_actor_time_retrieval | prevent | `prepare_observation` in [security_triage.py](../portfolio/security_triage.py) |
| M2 | executor_built_findings | prevent | `execute_investigation` in [security_triage.py](../portfolio/security_triage.py) |
| M3 | closed_operation_contract | fail_closed | `validate_plan`, `OPERATIONS` in [security_triage.py](../portfolio/security_triage.py) |
| M4 | evidence_precondition_abstention | fail_closed | `recommended_operation`, `policy_values` in [security_triage.py](../portfolio/security_triage.py) |
| M5 | snapshot_isolation | prevent | `investigate` in [security_triage.py](../portfolio/security_triage.py) |
| M6 | strict_json_boundary | fail_closed | `strict_json_loads` in [common.py](../portfolio/common.py) |
| M7 | event_deduplication | fail_closed | `normalize` in [telemetry.py](../portfolio/telemetry.py) |
| M8 | protocol_bound_input_hashes | detect | `verify_model_identity` in [model_identity.py](../portfolio/model_identity.py) |
| M9 | artifact_replay | detect | `replay` in [security_eval.py](../portfolio/security_eval.py) |

## Threat register

| ID | Threat | Failure modes | Mitigations | Probe | Residual risk |
|---|---|---|---|---|---|
| T1 | Hostile alert note steering the planner | F2, F4 | M2, M3 | `hostile_note` | Only the closed contract is tested; note text is not scanned. |
| T2 | Planner output outside the contract | F4, F6 | M3, M6 | `plan_escape` | Fixtures are contract tests, not a prompt-injection benchmark. |
| T3 | Foreign or out-of-window events | F1, F7 | M1, M7 | `scope_leakage` | Corpus completeness is a caller assertion. |
| T4 | Truncated or partial collection | F3 | M4 | `unsupported_negative` | The completeness flag cannot be verified here. |
| T5 | Backend mutates shared evidence | F5 | M5 | `evidence_aliasing` | Copies are not a sandbox for a malicious in-process plugin. |
| T6 | Model inputs changed after protocol freeze | F8 | M8, M9 | none (tests only) | Hashes are not locks; concurrent writers can race reads. |

Existing test paths per threat are listed in the register and rendered by
`python -m portfolio.threat_model render`. `validate_register` fails if a cited
implementation symbol, test, result file or taxonomy code does not exist, if a
failure mode or mitigation is unused, or if a threat has no residual-risk text.

## Abstention reasons

The executor abstains with one of these reasons: `incomplete_collection`,
`incomplete_window`, `missing_anchor`, `missing_policy`,
`event_budget_exceeded`, `planner_abstained`. Four of them are exercised by the
`unsupported_negative` probe; all appear in
[security_triage.py](../portfolio/security_triage.py). Each reason describes an
unmet evidence condition. None of them expresses a judgement about a request.

## Observed results retained from earlier runs

From [results/security_triage_v2/REPORT.md](../results/security_triage_v2/REPORT.md)
(reference linear policy, not an LLM; single seed; 24 held-out cases, 9 of which
expect abstention):

| Arm | Grounded correct | Correct abstentions | Failed plans |
|---|---:|---:|---:|
| adapted | 24 / 24 | 9 / 9 | 0 |
| rule | 24 / 24 | 9 / 9 | 0 |
| base | 6 / 24 | 0 / 9 | 18 |

The adapted policy tied the rule control; the random base's 18 failures are plan
rejections by the executor. These figures were not re-measured for this note.
The probes added here are deterministic checks of specific inputs, not new
performance measurements.

## Short post-style summary

*Where does the evidence boundary hold in an LLM-assisted triage workflow?*
The workflow lets a planner choose among two read-only procedures and
abstention, while the executor builds the finding and citations from evidence
retrieved for one actor and one window. Treating this as a threat model gives
six threats and eight failure modes, each tied to a code path and an existing
test. Four findings stand out:

1. The most valuable control is structural: the planner cannot write the
   finding, so a hijacked plan can only fail validation or choose a valid
   procedure that the semantic check compares with the evidence.
2. Abstention is useful as an evidence contract. It is a different thing from a
   refusal policy and the project makes no claim about the latter.
3. Several controls (snapshot copies, hashes, replay) detect or constrain
   accidents and tampering of specific kinds; they do not isolate a hostile
   in-process plugin or authenticate inference.
4. Every conclusion applies to synthetic data with shared templates. Nothing here
   supports a statement about unseen attacks or deployed performance.

## Requirement coverage

| Area | What is added | Evidence |
|---|---|---|
| Written research document (R02, R10) | This note: scoped threat model, taxonomy, retained results and limits. It is a writing sample for this project only, not published research and not evidence of professional authorship. | This file, `tests_security/test_threat_model.py::CommandAndNoteTests` |
| Threat modelling within triage scope (R06) | Threat register T1-T6 with executable probes. Scope is prompt-injection against this application, not cyber-capable model harm. | [threat_model.py](../portfolio/threat_model.py), `ProbeTests` |
| Taxonomy of failures and mitigations (R07) | F1-F8 and M1-M9 with kinds. Not a taxonomy of dangerous AI capabilities. | [threat_model.py](../portfolio/threat_model.py), `RegisterTests` |
| AI security and cyber background (R03, R05) | Maps existing security controls to threats; background remains limited to this project's integrity controls and audit replay. | Existing tests cited per threat |
| Literature mapping (R09, partial) | Keeps the existing paper mapping (Greshake et al. for untrusted retrieved text, Hu et al. for LoRA). Ongoing news or policy tracking is not evidenced. | [results/security_triage_v2/REPORT.md](../results/security_triage_v2/REPORT.md) |

Not covered by this section's table: refusal-policy proposals for model prompts (a
bounded proposal for structured agent requests is added in the last section),
publication or delivery of research, modelling of cyber-capable model capabilities, and
professional experience as a writer or analyst.

## Run and verify

```sh
.venv/bin/python -m unittest tests_security.test_threat_model -v
.venv/bin/python -m portfolio.threat_model check
.venv/bin/python -m portfolio.threat_model render
```

`check` validates the register against the repository, executes the five probes
against the real investigation code and prints `ok` or `failed` (exit status 1).
The full regression command remains `.venv/bin/python scripts/test_model_identity.py`,
which discovers the new test file with the original suites.

## Policy memo extension and requirement mapping

This section was appended later and leaves the text above unchanged. It adds
[docs/POLICY_MEMO.md](POLICY_MEMO.md), the checker
[portfolio/policy_memo.py](../portfolio/policy_memo.py) and
[tests_security/test_policy_memo.py](../tests_security/test_policy_memo.py). The
memo combines the register above with a qualitative case comparison, mitigation
recommendations and a computed comparison of three abstention policies on the 24
held-out synthetic cases (an analogy for over- and under-refusal trade-offs, not a
refusal policy). The checker fails if a cited file or symbol is missing, if the
memo's threat and control tables disagree with `portfolio/threat_model.py`, or if a
number in the memo differs from the computed profile.

The requirement labels in the earlier "Requirement coverage" table were assigned
before the job requirement list was fixed. The mapping below uses the current
identifiers and supersedes those labels.

| Requirement | Coverage | Implementation | Tests |
|---|---|---|---|
| R02 qualitative research methods | Partial. Conceptual case comparison from code paths, tests and retained reports; no interviews or coding. | [POLICY_MEMO.md](POLICY_MEMO.md) (case comparison) | `MemoConsistencyTests` in [test_policy_memo.py](../tests_security/test_policy_memo.py) |
| R03a writing | Partial. Written memo of bounded scope; not a publication. | [POLICY_MEMO.md](POLICY_MEMO.md), this note | `MemoConsistencyTests` (structure, references, numbers) |
| R07 threat modelling | Partial. Threats to this workflow, not harm from a cyber-capable model. | [threat_model.py](../portfolio/threat_model.py) | `RegisterTests`, `ProbeTests` in [test_threat_model.py](../tests_security/test_threat_model.py) |
| R08 taxonomies of mitigations | Partial. Failure-mode and control taxonomy (prevent, fail_closed, detect) for this workflow; no taxonomy of dangerous capabilities. | `MITIGATIONS`, `FAILURE_MODES` in [threat_model.py](../portfolio/threat_model.py) | `RegisterTests`; control-kind and threat mapping checks in `MemoConsistencyTests` |
| R09 refusal-policy proposals | Analogy only. Abstention policies compared on synthetic cases; no refusal-policy proposal. | `abstention_profile`, `score` in [policy_memo.py](../portfolio/policy_memo.py) | `ProfileTests` |
| R10 following publications | Weak. One cited paper used as motivation; no tracking evidenced. | [POLICY_MEMO.md](POLICY_MEMO.md) (literature pointers) | Path checks in `MemoConsistencyTests` |
| R11 writing on evaluation and mitigation recommendations | Partial. Six recommendations with the supporting evidence and its limits; unpublished. | [POLICY_MEMO.md](POLICY_MEMO.md) (recommendations) | `MemoConsistencyTests` |

Run: `.venv/bin/python -m unittest tests_security.test_policy_memo -v`,
`.venv/bin/python -m portfolio.policy_memo check` and
`.venv/bin/python -m portfolio.policy_memo profile`. Not covered: publication or
delivery of research, refusal-policy work on prompts, cyber-capability modelling and
ongoing literature monitoring.

## Lightweight verification path

The threat-model and policy-memo modules import only the Python standard library and
repository modules (the `numpy` and `sklearn` imports in `portfolio/telemetry.py`
appear to be deferred and not reached by these paths, which was read from the source
and not confirmed by a run). Running them without PyTorch or Transformers installed
has not been verified: earlier environment records in the repository describe a host
with CPU PyTorch 2.15.0+cpu, and this extension's own runs did not record a PyTorch
version. The focused commands below are the short path:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m unittest tests_security.test_threat_model tests_security.test_policy_memo -v
.venv/bin/python -m portfolio.policy_memo check
```

This path does not run the model-identity, tensor or HTTP suites. Those remain
covered by `.venv/bin/python scripts/test_model_identity.py`, which needs the ML
dependencies and takes substantially longer. Records: the earlier 124-test version
is described in the repository's earlier validation records and is not the current
state. The baseline output supplied for the saved combined command in the four-extension
state reports 216 tests and `OK` (timings vary between runs and hosts and are not quoted); it is that command's recorded output, not a
separate earlier review run, and it was not re-run while editing this note. A
164-test figure (historical, not backed by this validation, timing not quoted) comes from an earlier state with only the
threat-model and policy-memo tests; no artifact in the current record backs it and it
should not be relied on. An earlier attempt of this extension hit a 300-second command
limit on a Python command, so the focused check is kept separate from the full run. The
current worker manifest records one five-module focused run (94 tests, exit 0), the wheel
build (exit 0) and `python -m portfolio.mitigation_taxonomy check` (exit 0); the `check`
commands of `threat_model`, `policy_memo` and `request_policy` have no separate run in it
and are covered by unit tests that call `main`. Generated `*.verified-*.md` snapshots of this note and of
README.md and CODE_MAP.md that call a 124-, 164- or focused 40-test run the "latest"
validation describe earlier states, are superseded and are kept only as history.

## Mapping to the current requirement identifiers

This section is appended and leaves the text above unchanged. The two earlier
mapping tables used identifiers assigned before the requirement list was final.
The table below uses the current identifiers (R01-R11) and lists only
implementation and test paths that exist in the repository.

| Requirement | Coverage | Implementation | Tests |
|---|---|---|---|
| R01 quantitative and qualitative research methods | Partial. The abstention-policy comparison is a descriptive count over 24 synthetic cases; the case comparison in the memo is conceptual. No interviews or coding. | [policy_memo.py](../portfolio/policy_memo.py) (`score`, `abstention_profile`), [POLICY_MEMO.md](POLICY_MEMO.md) | `ProfileTests` in [test_policy_memo.py](../tests_security/test_policy_memo.py) |
| R02 writing | Partial. Two bounded written documents with scope limits; unpublished. | [POLICY_MEMO.md](POLICY_MEMO.md), this note | `MemoConsistencyTests`, `CommandAndNoteTests` |
| R03, R05 AI security interest and background | Partial. Controls of this workflow are mapped to threats with executable probes; no professional security experience is represented. | [threat_model.py](../portfolio/threat_model.py) (`run_probes`) | `ProbeTests` in [test_threat_model.py](../tests_security/test_threat_model.py) |
| R06 threat modelling | Partial. Threats to this triage workflow (T1-T6), not harm from a cyber-capable model. | [threat_model.py](../portfolio/threat_model.py) (`THREATS`, `validate_register`) | `RegisterTests`, `ProbeTests` |
| R07 taxonomies | Partial. Failure modes F1-F8 and mitigations M1-M9 (prevent, fail_closed, detect); no taxonomy of dangerous capabilities. | `FAILURE_MODES`, `MITIGATIONS` in [threat_model.py](../portfolio/threat_model.py) | `RegisterTests` (every reference must resolve to existing code and tests) |
| R08 refusal-policy proposals | Not covered at this point in the note; the last section adds a bounded proposal for structured agent requests. Abstention here is an evidence contract and the three-policy comparison is an analogy; no proposal about which prompts a model should decline. | `abstention_profile` in [policy_memo.py](../portfolio/policy_memo.py) | `ProfileTests` |
| R09 following publications | Weak. One paper is cited as motivation; ongoing tracking is not evidenced. | [POLICY_MEMO.md](POLICY_MEMO.md) (literature pointers) | Path checks in `MemoConsistencyTests` |
| R10 papers and posts on evaluation and mitigation | Partial. A technical project memo with recommendations and limits; not a publication. | [POLICY_MEMO.md](POLICY_MEMO.md) | `MemoConsistencyTests` |
| R11 publishing or delivering research | Not covered. | none | none |

Run results are summarised in "Lightweight verification path" above; no additional
execution result is claimed here. Requirement identifiers differ between the mapping
tables of this note because they follow different extension briefs; each table is
labelled with its section.

## Request decision policy and evidence-graded taxonomy

This section is appended and leaves the text above unchanged. It adds a request
decision policy for the triage agent and an evidence-graded version of the
mitigation taxonomy. The earlier tables above state that refusal-policy work was not
covered; the table below supersedes that statement for the bounded case described
here and for no wider one.

New files:

| File | Purpose |
|---|---|
| [portfolio/request_policy.py](../portfolio/request_policy.py) | Ordered rules P1-P8 that decide allow, refuse or abstain for a structured request (operation, alert ID, optional caller-supplied disposition); a comparison of four policies over synthetic request variants; a consistency checker for the proposal. |
| [portfolio/mitigation_taxonomy.py](../portfolio/mitigation_taxonomy.py) | Checker and renderer for the evidence-graded taxonomy (implemented, tested_in_software, measured). |
| [docs/policy/REFUSAL_POLICY_PROPOSAL.md](policy/REFUSAL_POLICY_PROPOSAL.md) | Written proposal: rules, representative requests, computed comparison, open questions, limits. |
| [docs/policy/mitigation_taxonomy.json](policy/mitigation_taxonomy.json), [docs/policy/MITIGATION_TAXONOMY.md](policy/MITIGATION_TAXONOMY.md) | Controls M1-M9 from the register plus extension control M10, each with implementation symbols, tests and a grade. |
| [docs/policy/MITIGATION_RECOMMENDATIONS.md](policy/MITIGATION_RECOMMENDATIONS.md) | Short unpublished summary of seven recommendations, each tied to repository evidence and its limit. |
| [tests_security/test_request_policy.py](../tests_security/test_request_policy.py), [tests_security/test_mitigation_taxonomy.py](../tests_security/test_mitigation_taxonomy.py) | Success and failure tests for both modules and the documents. |

Behaviour that the tests exercise:

- Each rule P1-P8 is reached by at least one request, and the decision never depends on
  the alert note (the hostile-note case decides identically with a benign note).
- Every request that the policy does not allow also produces no citations and no response
  actions when it is forced through the unchanged executor; every allowed request
  completes with the dataset's expected disposition.
- Patching out the evidence precondition or the scope rule makes the comparison report
  unsupported or harmful allows, so the comparison is sensitive to the controls it
  describes.
- The proposal, the taxonomy table and the JSON are checked against each other and against
  the repository. A broken symbol, a changed rule, a changed count, an upgraded grade
  without a measurement, or a number attached to an unmeasured control is reported.

Evidence grades and what supports them: eight controls are graded tested_in_software and
two (M3 and M4) are graded measured, based on the retained held-out table in
[results/security_triage_v2/REPORT.md](../results/security_triage_v2/REPORT.md). That
table comes from a reference linear policy (not a language model), a single seed and
synthetic data with shared templates, and was not re-measured for this section.

Requirement mapping with the current identifiers:

| Requirement | Coverage | Implementation | Tests |
|---|---|---|---|
| R02 writing | Partial. Three further bounded written documents; unpublished. | [REFUSAL_POLICY_PROPOSAL.md](policy/REFUSAL_POLICY_PROPOSAL.md), [MITIGATION_RECOMMENDATIONS.md](policy/MITIGATION_RECOMMENDATIONS.md) | `ProposalTests` in [test_request_policy.py](../tests_security/test_request_policy.py), `DocumentTests` in [test_mitigation_taxonomy.py](../tests_security/test_mitigation_taxonomy.py) |
| R03, R05 AI security interest and background | Partial. Controls are mapped to tests and result files by grade; no professional security experience is represented. | [mitigation_taxonomy.json](policy/mitigation_taxonomy.json) | `TaxonomyDataTests` |
| R06 threat modelling | Partial. No new threats; the rules P1-P4 and P6 act on the register's T1-T4 request surface. The scope remains this workflow, not cyber-capable model harm. | [threat_model.py](../portfolio/threat_model.py), [request_policy.py](../portfolio/request_policy.py) (`decide`) | `DecisionTests` |
| R07 taxonomies | Partial. Evidence-graded mitigation taxonomy of this workflow; no taxonomy of dangerous capabilities. | [mitigation_taxonomy.py](../portfolio/mitigation_taxonomy.py) (`check_taxonomy`) | `TaxonomyDataTests`, `DocumentTests` |
| R08 refusal-policy proposals | Partial. A proposal for structured requests to one agent with allow, refuse and abstain outcomes; not a policy for language-model prompts. | [request_policy.py](../portfolio/request_policy.py) (`decide`, `request_profile`) | `DecisionTests`, `ProfileTests` |
| R09 following publications | No new evidence. | none | none |
| R10 papers and posts on mitigation recommendations | Partial. A short unpublished recommendations document with limits. | [MITIGATION_RECOMMENDATIONS.md](policy/MITIGATION_RECOMMENDATIONS.md) | `DocumentTests` |
| R11 publishing or delivering research | Not covered. | none | none |

Run and verify:

```sh
.venv/bin/python -m unittest tests_security.test_request_policy tests_security.test_mitigation_taxonomy -v
.venv/bin/python -m portfolio.request_policy check
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

Not covered by this section: harm modelling of cyber-capable models, a taxonomy of
dangerous capabilities, refusal of natural-language prompts, a harmful-prompt corpus,
human or model evaluation, publication, and delivery to a customer. The comparison of
policies is a conformance check on synthetic request variants whose labels follow from
the same rule design, so it shows consistent implementation and not that the rules are
the right ones.

## Retained snapshots and recorded runs

The repository root also holds `README.verified-*.md`, `CODE_MAP.verified-*.md` and
`docs/application-d3322158.verified-*.md` files. They are retained earlier states of
these documents. Each snapshot that quoted test counts, timings or the set of commands
that were run now ends with a notice saying those figures are unverified historical
quotations. The record this extension relies on is the following:

- The saved baseline output of `.venv/bin/python scripts/test_model_identity.py`
  reports 216 tests and OK. No timing is quoted here.
- The current manifest records a focused run of five test modules (2 preservation,
  20 threat-model, 22 policy-memo, 26 request-policy and 24 mitigation-taxonomy tests;
  94 in total, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`.
- Among the extension's `check` commands, only the mitigation-taxonomy one has a
  standalone recorded run. The `threat_model`, `policy_memo` and `request_policy`
  checks are covered only by unit tests that call `main`.

## Review follow-up: checker hardening and scratch directories

This section is appended and leaves the text above unchanged. It records a review
follow-up in which two checkers were tightened and a provenance question about
scratch directories was answered. No retained result, original test or measurement was
changed, and nothing in this section was executed by the author of the change; the
commands at the end are what a worker should run.

Checker changes, each with new tests:

| Change | Implementation | Tests |
|---|---|---|
| Result files, implementation references and test references named in `mitigation_taxonomy.json` are resolved under the repository root only. Absolute paths, `..` segments and symlinks that leave the tree are reported instead of being accepted when the target exists elsewhere. | `_confined`, `_ref_exists`, `check_taxonomy` in [mitigation_taxonomy.py](../portfolio/mitigation_taxonomy.py) | `test_measurement_file_outside_the_repository_is_rejected`, `test_implementation_and_test_references_outside_the_repository_are_rejected` in [test_mitigation_taxonomy.py](../tests_security/test_mitigation_taxonomy.py) |
| Malformed taxonomy data (an entry that is not an object, non-list `implementation` or `tests`, a non-string measurement file or excerpt) produces a problem message instead of an exception. | `check_taxonomy` | `test_malformed_entries_are_reported_instead_of_crashing` |
| The `scope_leakage` probe now states precisely what it checks. Events from a foreign actor or after the window (ids 0-7) must not be cited. In-window events from another source address (ids 8-11) belong to the same actor and window, so the executor correctly cites them as inspected evidence; the probe instead verifies that none of them is counted as a match for the anchor's address. A new observed key, `other_ip_matched`, reports the violation. | `probe_scope_leakage` in [threat_model.py](../portfolio/threat_model.py) | `test_scope_probe_detects_other_ip_events_counted_as_matches`, `test_scope_probe_allows_other_ip_events_to_be_cited_as_inspected_evidence` in [test_threat_model.py](../tests_security/test_threat_model.py) |

Scratch directories. A review listed directories named `tmp<random>/retry-...` in the
working tree, including a `REPORT.md` that reports a pretrained-model backend. They are
not produced by this extension and are not results of it. The names match the original
model-identity suites
([test_pretrained_identity.py](../tests_ml_identity/test_pretrained_identity.py),
[test_checkpoint_layouts.py](../tests_ml_identity/test_checkpoint_layouts.py) and
[test_model_identity.py](../tests_security/test_model_identity.py)), which build a pipeline named
`"retry-" + stage` inside `tempfile.TemporaryDirectory(dir=Path.cwd())`. Those
directories are normally removed when a run finishes and remain only when a run is
interrupted (an earlier attempt hit a command time limit). Their reports describe tiny
random-weight models used to test integration, so the figures in them are not
measurements of pretrained-model quality and are not cited anywhere in this repository.
The author of this change had no shell and could not delete them; `.gitignore` now
carries a `tmp*/` pattern so they are not tracked, and they should be removed from any
published tree. The extension's own focused tests do not write into the working
directory.

Run and verify:

```sh
.venv/bin/python -m unittest tests_security.test_threat_model tests_security.test_policy_memo tests_security.test_request_policy tests_security.test_mitigation_taxonomy -v
.venv/bin/python -m portfolio.mitigation_taxonomy check
.venv/bin/python -m portfolio.threat_model check
```

Limits are unchanged: the checkers confirm that references resolve inside the
repository and that documents agree with code; they do not establish that a control
resists unseen attacks, and the synthetic data and single-seed measurements remain as
described above.

## Repair: protected `.gitignore` restored and scratch directories isolated

This section is appended and leaves the text above unchanged. It supersedes one
statement in the preceding section: the root `.gitignore` no longer carries a `tmp*/`
pattern.

Defect. The repository's preservation check
([test_preservation.py](../tests_security/test_preservation.py), which compares the
workspace to `results/model_identity_validation/baseline.json` through
[check_preservation.py](../scripts/check_preservation.py)) pins the root `.gitignore` by
SHA-256, and `.gitignore` is not in that script's list of permitted changes. The earlier
`tmp*/` lines changed the file's hash, so the check reported `.gitignore` under
`unexpected_changes` and failed.

Repair. The root `.gitignore` is back to its original 560-byte content. Each leftover
scratch directory from interrupted runs of the original model-identity suites (see the
previous section) now holds its own one-line `.gitignore` containing `*`, so version
control ignores that directory's contents without touching any protected file. These
directories are not results of this extension and are not cited anywhere. They were not
deleted, because the author of this change had no shell; they can be removed from a
published tree.

Regression. `tests_security.test_preservation` already covers this defect: it fails
whenever a protected baseline file such as `.gitignore` is altered. The new focused test
command below runs it together with the extension's four test modules.

Time limit. A previous attempt exceeded its command time limit, which is when the scratch
directories are left behind. The combined suite
(`.venv/bin/python scripts/test_model_identity.py`, which loads real tiny models) is
therefore not part of the focused command; it remains runnable separately and has not
been re-run for this repair.

Nothing in this section was executed by the author of the change; the commands are for
a worker to run:

```sh
.venv/bin/python -m unittest tests_security.test_preservation tests_security.test_threat_model tests_security.test_policy_memo tests_security.test_request_policy tests_security.test_mitigation_taxonomy
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Correction: recorded test counts

This section is appended. A review found that earlier text in README.md, CODE_MAP.md and
this note misstated two recorded figures, and those statements were corrected in place
to match the recorded output:

- The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads
  `Ran 216 tests ... OK`, not 211.
- The focused run covers five modules, not four: `tests_security.test_preservation`
  (2 tests), `test_threat_model` (20), `test_policy_memo` (22), `test_request_policy`
  (26) and `test_mitigation_taxonomy` (24), for 94 tests in total with exit 0.

No code, test or retained result changed with this correction. The figures describe the
recorded run only and are restated from recorded output, not from these notes.

## Correction: retained snapshot notices and banners

This section is appended and leaves the text above unchanged. A later review found that
the retained `README.verified-*.md`, `CODE_MAP.verified-*.md` and
`docs/application-d3322158.verified-*.md` files still quoted the earlier figures (211 and
92 tests for the saved combined command; 87 tests and four modules for the focused run)
and, in some, a standalone `request_policy check` run that the manifest does not contain.

What changed, in Markdown only:

- In the 47 snapshots that ended with a "Superseded snapshot notice", the figures in that
  notice now read 216 tests for the saved combined command and a five-module focused run
  of 94 tests (preservation, threat-model, policy-memo, request-policy and
  mitigation-taxonomy modules).
- The 27 snapshots whose bodies still quote the older figures, 15 of which had no notice,
  now open with a "Superseded snapshot, figures corrected" banner under the title that
  gives the same corrected figures, says that the body describes an earlier state, and
  states that only `python -m portfolio.mitigation_taxonomy check` has a standalone
  recorded run.
- Snapshot bodies were not rewritten line by line. They remain historical copies and are
  not validation records; the authoritative statements are `README.md`, `CODE_MAP.md`
  and this note.

No code, test, result file or measurement changed. Nothing was executed for this
correction; the figures are the recorded ones (216 baseline tests; 94 tests in the
five-module run, 2 + 20 + 22 + 26 + 24) and the worker re-executes the commands below.

```sh
.venv/bin/python -m unittest tests_security.test_preservation tests_security.test_threat_model tests_security.test_policy_memo tests_security.test_request_policy tests_security.test_mitigation_taxonomy
.venv/bin/python -m portfolio.mitigation_taxonomy check
```
