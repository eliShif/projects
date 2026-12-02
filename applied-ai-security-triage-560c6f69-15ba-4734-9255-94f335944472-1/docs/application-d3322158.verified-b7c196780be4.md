# Threat model and failure taxonomy for the triage workflow

This note extends the Applied AI Security Triage project with a written research
document and an executable register. It adds new files and leaves existing source,
tests and results unchanged; later Markdown edits correct stale validation, technology and standard-library wording and table formatting, and add clarification sections. The register lives in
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
  about which prompts a model should decline. No refusal-policy work is present
  in this project.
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

Not covered: refusal-policy proposals, publication or delivery of research,
modelling of cyber-capable model capabilities, and professional experience as a
writer or analyst.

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

This section was appended later; the text above is otherwise as first written, apart from the wording corrections described in the opening paragraph. It adds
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

The threat-model and policy-memo code is written to import only the Python standard library at run
time (`numpy` and `sklearn` imports in `portfolio/telemetry.py` are deferred and are
not reached by these paths). The memo checks are therefore not expected to need
PyTorch or Transformers. This was not verified in a torch-free environment: the latest validation ran with CPU PyTorch 2.15.0+cpu installed. The commands are:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m unittest tests_security.test_threat_model tests_security.test_policy_memo -v
.venv/bin/python -m portfolio.policy_memo check
```

This path does not run the model-identity, tensor or HTTP suites. Those remain
covered by `.venv/bin/python scripts/test_model_identity.py`, which needs the ML
dependencies and takes substantially longer (an earlier run of the
124-test version is quoted as taking about 122 seconds; that timing has no retained record in this validation and is unrecorded). An earlier attempt of this
extension hit a 300-second command limit on a Python command, so the focused check is
kept separate from the full run. No result of a full run is claimed in this section.

---

**Superseded snapshot notice.** This file is a retained earlier state of a document from this extension. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](../README.md) and [application-d3322158.md](application-d3322158.md).
