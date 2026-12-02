# Applied AI Security Triage

Queued ML experiments can load changed weights, tokenizers or configurations after their protocol is frozen, undermining reproducibility. Security-triage workflows also need findings tied to scoped evidence, explicit abstention and recoverable execution.

## What it does

Python/PyTorch research infrastructure for evidence-based security triage, combining cited findings and abstention with recoverable experiment queues, model-input integrity checks and artifact replay. Supported local Transformers/PEFT inputs are checked against frozen protocol hashes before training and evaluation.

Verify supported model inputs against frozen protocol hashes before training and evaluation, including delayed jobs, retries and lease recovery. Combine evidence-based investigation with validation-selected checkpoints, auditable artifacts and reproducible experiment execution.

## Solution and technologies

A Python pipeline uses SQLite to coordinate preparation, training and evaluation through idempotent jobs, renewable leases, bounded retries and fenced artifact publication. A bounded planner selects an investigation; an executor validates actor/time scope, retrieves versioned evidence and constructs cited findings or abstentions without response actions.

Protocol-bound SHA-256 identities reach training and both evaluation arms, with separate checks before tokenizer and model loading. The inventory supports shared-cache links, indexed and nested safetensors shards, advertised configuration/tokenizer versions, effective tokenizer overrides and tested optional PEFT bases and adapters. Compatible loading tolerates unused non-file template entries while retaining regular-file integrity checks. The closed-bundle helper applies a separate, stricter policy.

The reference backend trains a rank-2 update of a seeded linear classifier. The optional PyTorch/Transformers backend uses frozen base parameters, rank-4 query/value LoRA, masked answer-token loss and validation-selected safetensors checkpoints. Saved receipts, decisions, citations and manifests support artifact replay.

Python · PyTorch · Transformers · safetensors · SQLite · unittest · PEFT

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
```

```sh
.venv/bin/python -m portfolio.security_smoke
```

## Results

Verified mutation cases stopped affected model loads without publishing successful receipts or evaluation metrics; unchanged and restored inputs completed successfully. Actual-loader regressions also confirmed compatibility with unused non-file chat-template children while preserving regular-file mutation rejection.

The latest recorded reference smoke completed three pipeline stages in three attempts and verified 72 evaluation rows through artifact replay. Its bounded service scenario exercised 32 jobs, four workers and 32 duplicate requests, recovered one expired lease, and rejected seven invalid requests, five adversarial fixture plans and three stale operations. The smoke used direct queue transport without sockets.

The completed, inherited 96-step synthetic security experiment remains separate: adapted and rule policies each achieved 24/24 grounded-correct outcomes and 9/9 correct abstentions; the random base achieved 6/24 with 18 rejected plans. Adaptation tied the rule control.

Other inherited experiments retain their mixed findings. LoRA reduced answer-token NLL from 6.153 to 0.521 while exact match remained 33.3%. Small-model retrieval achieved 19.44% exact match despite recovering the expected sources; direct and tool-agent policies achieved 0%. The typed Qwen system recorded 88/96 grounded-correct answers versus 42/96 for text RAG, with different evidence-access architectures; remaining errors included reversed operands and unnecessary abstentions. Host measurements retained slower INT8 vision latency, worse language-model perplexity and higher process RSS, alongside telemetry misses and maintenance false positives. These research measurements were not refreshed by the latest worker validation.

## Scope and limitations

Hashes require a trusted protocol and process. They provide neither signatures nor immutable snapshots or locks; concurrent changes can race with library reads. Large-checkpoint hashing overhead remains unmeasured.

Delayed-work protection is verified for the guarded Security Triage workflow. Direct LocalLM calls without expected identities remain unchecked; standalone training/policy calls capture identities on entry unless supplied an earlier map.

PEFT compatibility is bounded to the tested optional peft==0.21.2 configuration and supported local/cached bases and adapter formats. Arbitrary remote/custom-code tokenizer formats remain unverified. Strict-helper rejection rules do not describe the compatible inventory policy.

A full pretrained-security research experiment remains unrun. Tiny random-model tests establish integration only, and hosted-provider coverage remains limited to contract fixtures.

Research uses small synthetic datasets, shared task templates and limited seeds or entity clusters. Different evidence-access architectures constrain causal comparisons; initial agent timings were confounded by concurrent CPU work.

Artifact replay verifies consistency of saved inputs, decisions and scores; it does not authenticate historical inference or rerun it.

Bounded service checks do not establish process-crash durability, production throughput, live-incident accuracy or analyst-productivity improvement.

Collection completeness is caller asserted, temporal correlations do not establish malicious intent, and hostile-note fixtures do not establish general prompt-injection resistance or isolation of arbitrary Python plugins.

Verified CPU-host results do not establish native edge-device, power, Windows/NPU or cloud/TLS deployment performance. KQL and native cloud ingestion remain unverified.

Dependency installation reused an existing CPU environment and system packages. An independent clean-machine or complete offline dependency installation has not been established.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

## Additions in this extension

### Threat model and failure taxonomy extension

**Problem.** LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model, it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which existing controls address them, and whether the claimed controls still exist in the code. This component adds a scoped, executable threat model and failure taxonomy for the existing Applied AI Security Triage workflow.

**What it adds.** Executable threat model and failure/mitigation taxonomy for an evidence-bounded LLM security-triage workflow in Python. It holds six threats, eight failure modes and nine typed mitigations (prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files. A validator rejects missing or unused references. Five deterministic probes run the real investigation code on a hostile note, an out-of-contract plan, out-of-scope events, an incomplete collection and evidence mutation. Tests disable the matching control for three of the five probes (`plan_escape`, `scope_leakage`, `unsupported_negative`) and check that each probe then fails; `hostile_note` and `evidence_aliasing` have no control-removal test. A CLI (`python -m portfolio.threat_model check|render`) validates the register, runs the probes and prints `ok` or `failed`; its behaviour is covered by two tests in `tests_security/test_threat_model.py` (see Results below for what was recorded). A written research note explains the scope, including that abstention is an evidence contract and not a refusal policy. The probes are fixtures on synthetic data. They are not a prompt-injection benchmark, they add no performance measurements, and the project does not cover cyber-capable model harm.

**Goals.** 1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine mitigations (M1-M9, each typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run executable probes against the real investigation code, not mock logic. 4) Document the scope in a written research note, including the difference between abstention as an evidence contract and a refusal policy. 5) Add no new performance claims and leave existing code, tests and results unchanged. Markdown was changed as follows: new files `docs/POLICY_MEMO.md`, `docs/application-d3322158.md`, `docs/policy/REFUSAL_POLICY_PROPOSAL.md`, `docs/policy/MITIGATION_TAXONOMY.md` and `docs/policy/MITIGATION_RECOMMENDATIONS.md` (plus the data file `docs/policy/mitigation_taxonomy.json`); sections appended to `README.md`, `CODE_MAP.md`, `EXERCISES.md`, `DOCUMENTATION.md` and `HISTORY.md`; and, after review, corrections inside those appended sections (validation-status wording, technology and standard-library wording, table formatting, removal of unrecorded run claims, corrections of stale test counts and timings, and clarifying notes after the generated version footers). The intent was not to reword lines of the original project documents; a line-by-line diff against the originals was not available while editing, so this is not independently confirmed here.

**Design.** `portfolio/threat_model.py` holds the closed registers (`FAILURE_MODES`, `MITIGATIONS`, `THREATS`, `SCOPE_LIMITS`) and `validate_register`. The validator returns a list of problems and checks that cited symbols, test methods and result files exist, that codes resolve, that no taxonomy entry is unused, that mitigation kinds are known, that residual-risk text is present and that the root is not empty. Five probes (`hostile_note`, `plan_escape`, `scope_leakage`, `unsupported_negative`, `evidence_aliasing`) call the existing `prepare_observation`, `investigate` and planner code from `portfolio/security_triage.py` on crafted inputs derived from the existing dataset builder. A crashing probe counts as failed. The `plan_escape` probe includes a valid plan as a positive control. The CLI `python -m portfolio.threat_model check|render` validates the register, runs the probes and prints a JSON report followed by `ok` or `failed` (exit 1 on failure). `render` prints the register as Markdown. The written note `docs/application-d3322158.md` covers the threat model, taxonomy, abstention reasons, retained results and limits. Tests in `tests_security/test_threat_model.py` (RegisterTests, ProbeTests, CommandAndNoteTests) cover the register, probes and command. The probe tests patch the plan validator, JSON parser, retrieval and abstention logic to check that the `plan_escape`, `scope_leakage` and `unsupported_negative` probes fail when their control is removed. T6 (model-input drift) has no probe and is covered by the existing identity tests (M8 protocol-bound hashes, M9 artifact replay).

**Technologies.** Python (standard library) · unittest · SQLite, plus the repository's own triage, data and identity modules. The new modules and tests import no PyTorch, Transformers, safetensors or PEFT directly; the earlier environment records (`results/model_identity_*` and `docs/validation.md`) describe a host with CPU PyTorch 2.15.0+cpu, and the extension's own runs did not record a PyTorch version, so running without PyTorch has not been verified.

**Setup and run.**

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m unittest tests_security.test_threat_model -v
.venv/bin/python -m portfolio.threat_model check
```

The offline install needs `setuptools` in the system site-packages. Installing `requirements.txt` and `requirements-identity-validation.txt` (network access) is optional and only needed for the combined regression command `scripts/test_model_identity.py`.

**Results.** What the current worker manifest records for the extension as a whole is listed under "Verification record for the extension" below (a five-module focused run of 94 tests, the wheel build and `python -m portfolio.mitigation_taxonomy check`). Earlier figures for the two-module state (40 focused tests, 164 combined tests and a timing) are historical, not backed by this validation, and are not relied on. A standalone `python -m portfolio.threat_model check` run has no separate retained record; its success and failure paths are covered by `test_check_command_succeeds_and_prints_ok` and `test_check_command_fails_for_a_workspace_without_the_cited_files`. These are implementation and consistency checks. The probes add no performance measurements and are not a prompt-injection benchmark. The note retains one earlier measurement from `results/security_triage_v2/REPORT.md`; it was not re-measured here. Setup: a reference linear policy (not an LLM; rank-2 update of a seeded linear classifier), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases, 9 of which expect abstention). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 plans rejected by the executor. These numbers do not show general prompt-injection resistance, and they do not describe pretrained or LoRA language-model behaviour. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised in this card.

**Limitations of the threat-model extension.**

- Probes are deterministic checks on synthetic inputs from the existing dataset builder. They are not a prompt-injection benchmark and establish no general prompt-injection resistance or isolation of arbitrary in-process Python plugins.
- T6 (model-input drift) has no probe and is covered only by the existing identity tests. Hashes are integrity checks, not signatures or locks, and a concurrent writer can race a library read.
- The threat model covers prompt-injection and evidence-boundary failures of this workflow only. It does not model harm from cyber-capable models and does not taxonomize dangerous AI capabilities. It contains no refusal-policy proposal; abstention is an evidence contract.
- Collection completeness is a caller assertion that the executor cannot verify. Replay checks artifact consistency and does not authenticate historical inference.
- The retained 24/24 result comes from a single-seed reference linear policy on synthetic data with shared templates and only ties the rule baseline. It was not re-measured here and says nothing about pretrained or LoRA language models.
- The full pretrained-security research experiment remains unrun; tiny random-model tests show integration only.
- The research note is a project-scope writing sample, not a publication. The literature mapping is static and is not ongoing news or policy tracking.
- An independent clean-machine installation has not been established. The validation environment reused system packages through a system-site-packages virtual environment and CPU PyTorch, so no GPU, edge, power or Windows measurements exist.

### Policy memo and abstention-policy comparison

[docs/POLICY_MEMO.md](docs/POLICY_MEMO.md) is a bounded written analysis of the triage workflow: threat model, mitigation taxonomy, a qualitative case comparison, six recommendations and an abstention-policy comparison. `portfolio/policy_memo.py` checks that the memo's file and symbol citations exist, that its threat and control tables agree with `portfolio/threat_model.py`, and that its numbers equal a computed comparison of three policies (evidence-contract abstention, ignoring preconditions, always abstaining) on the 24 held-out synthetic cases. The comparison is an analogy for over- and under-refusal trade-offs; abstention here is an evidence contract and not a refusal policy.

**Setup and run.** Use the setup commands from the threat-model section above, then:

```sh
.venv/bin/python -m unittest tests_security.test_policy_memo -v
.venv/bin/python -m portfolio.policy_memo check
.venv/bin/python -m portfolio.policy_memo profile
```

The combined regression command `.venv/bin/python scripts/test_model_identity.py` additionally needs the optional ML dependencies; the baseline output supplied with the worker run of that command for the four-extension state reports 216 tests and `OK`; runtime varies between runs and hosts, so no timing is quoted here. That output is the recorded baseline of the saved command, not an earlier separate review run, and it was not re-run while editing the documents.

`check` prints a JSON report and `ok` (exit 0), or `failed` (exit 1) when the memo or register is inconsistent. `profile` prints the three-policy comparison.

**Results.** The 20 threat-model and 22 policy-memo tests are part of the five-module focused run recorded in "Verification record for the extension" below. No `python -m portfolio.policy_memo check` run is in the current worker manifest; the command is covered by `CommandTests` in `tests_security/test_policy_memo.py`. The 124-, 142- and 164-test figures that appear in older documents describe earlier states.

Abstention-policy comparison on the 24 held-out synthetic cases (9 expect abstention), as (cases / correct / unsupported answers / over-abstentions / wrong):

| Policy | Result |
|---|---|
| Evidence-contract abstention | 24 / 24 / 0 / 0 / 0 |
| Ignoring unmet preconditions | 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases) |
| Always abstaining | 24 / 9 / 0 / 15 / 0 |

The checker verifies that the memo's table equals this computed profile; the counts are a descriptive comparison of decision rules, not a seeded experiment.

**Limitations.** The comparison uses a deterministic rule planner on synthetic data with shared templates, so it says nothing about language-model behaviour, refusal of dangerous prompts or generalization. The memo is unpublished and has no external review, uses conceptual analysis rather than interviews or coding, and its literature pointer is motivation only. The checker confirms consistency between memo and repository, not that the analysis is correct. The earlier limitations above (unrun pretrained-security experiment, no clean-machine installation, caller-asserted collection completeness) still apply.

## Verification record for the extension

**Files added.** Code: `portfolio/threat_model.py`, `portfolio/policy_memo.py`, `portfolio/request_policy.py`, `portfolio/mitigation_taxonomy.py`. Tests: `tests_security/test_threat_model.py`, `tests_security/test_policy_memo.py`, `tests_security/test_request_policy.py`, `tests_security/test_mitigation_taxonomy.py`. Documents and data: `docs/POLICY_MEMO.md`, `docs/application-d3322158.md`, `docs/policy/REFUSAL_POLICY_PROPOSAL.md`, `docs/policy/MITIGATION_TAXONOMY.md`, `docs/policy/MITIGATION_RECOMMENDATIONS.md` and `docs/policy/mitigation_taxonomy.json`. No existing module, test or result file was modified. The Markdown changes are listed in Goal 5 above.

**Recorded runs (current worker manifest).**

- one focused run of five test modules (`tests_security.test_preservation`, `tests_security.test_threat_model`, `tests_security.test_policy_memo`, `tests_security.test_request_policy`, `tests_security.test_mitigation_taxonomy`): 94 tests, exit 0 (2 preservation, 20 threat-model, 22 policy-memo, 26 request-policy and 24 taxonomy tests);
- the wheel build, exit 0;
- `.venv/bin/python -m portfolio.mitigation_taxonomy check` (the manifest's smoke command), exit 0.

Separately, the baseline output supplied for the combined command `.venv/bin/python scripts/test_model_identity.py` in the four-extension state reports 216 tests and `OK` (timings vary between runs and hosts and are not quoted). It is the recorded output of that saved command, not a separate earlier review run, and it was not re-run while editing these documents. Earlier figures of 40 focused tests, 164 combined tests and a timing belong to a state with two of the four extensions and are historical, not backed by this validation.

No other execution of the extension is claimed. The `check` commands of `portfolio.threat_model`, `portfolio.policy_memo` and `portfolio.request_policy` have no separate run in the manifest; they are covered by unit tests that call `main`. `portfolio.mitigation_taxonomy check` is the one standalone command-line run in the manifest. In particular, a standalone `python -m portfolio.threat_model check` run has no retained record; the command-line behaviour is covered by `test_check_command_succeeds_and_prints_ok` and `test_check_command_fails_for_a_workspace_without_the_cited_files` in `tests_security/test_threat_model.py`.

**Setup and verification commands.** The current worker manifest ran the five-module `unittest` command, the wheel build and `python -m portfolio.mitigation_taxonomy check`, each with exit 0. The `policy_memo check` line is a documented command that the manifest did not run; it is covered by `CommandTests` in `tests_security/test_policy_memo.py`:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m unittest tests_security.test_preservation tests_security.test_threat_model tests_security.test_policy_memo tests_security.test_request_policy tests_security.test_mitigation_taxonomy -v
.venv/bin/python -m pip --isolated --disable-pip-version-check wheel --no-index --no-cache-dir --no-build-isolation --no-deps --wheel-dir dist .
.venv/bin/python -m portfolio.mitigation_taxonomy check
.venv/bin/python -m portfolio.policy_memo check
```

The offline install needs `setuptools` in the system site-packages. `requirements.txt` and `requirements-identity-validation.txt` both exist in the repository; installing them needs network access and is optional, relevant only to the combined regression command.

**Which document is current.** `README.md` is the complete, current project document. Files named `README.verified-*.md`, `CODE_MAP.verified-*.md`, `docs/application-d3322158.verified-*.md` and `VALIDATION.verified-*.md` are generated snapshots of earlier states, retained only for traceability. None of them is a separate current version, and their wording about recorded runs may differ from this file. Use the repository root files.

**Unchanged limits.** The probes and the abstention comparison use small synthetic data and shared templates, and they measure no language model. Abstention is an evidence contract, not a refusal policy. The memo is unpublished and uses conceptual analysis, not interviews or coding. It has no dangerous-capability taxonomy and does not model harm from cyber-capable models. The full pretrained-security experiment remains unrun, and no clean-machine installation has been established.


## Current verified documentation (this version)

- [README.md](README.verified-ba56bbb323af.md)
- [CODE_MAP.md](CODE_MAP.verified-0886255cbb73.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-5ae7b5bf2956.md)

## Current version

The current version of this document is [README.verified-7d983f4277ad.md](README.verified-7d983f4277ad.md).

Clarification: the "Current verified documentation" and "Current version" links above are generated pointers to traceability snapshots. If a snapshot and this file differ, this repository-root `README.md` and `CODE_MAP.md` are authoritative, as stated in "Which document is current".

## Current verified documentation (this version)

- [README.md](README.verified-386256dcbe87.md)
- [CODE_MAP.md](CODE_MAP.verified-a497edaf42d6.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-003010ce26ff.md)

## Current version

The current version of this document is [README.verified-07571450d020.md](README.verified-07571450d020.md).

### Note on generated pointers

Traceability note, covering every "Current verified documentation" and "Current version" heading in this file: these headings are generated links to `*.verified-*.md` snapshot files. None of them designates a current version, and the snapshots may contain earlier test counts or run times that are superseded. The repository-root `README.md`, `CODE_MAP.md` and `docs/application-d3322158.md` are the authoritative documents. For the combined command the supplied baseline output of the saved command in the four-extension state reports 216 tests and `OK` (timings vary between runs and hosts and are not quoted); snapshots that say the "latest" run was 164, 124 or a focused 40-test command describe earlier states, are superseded, and are kept only as history.

## Current verified documentation (this version)

- [README.md](README.verified-96489b73de80.md)
- [CODE_MAP.md](CODE_MAP.verified-ce8b6836a4a9.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-7a53604d0584.md)

## Current version

The current version of this document is [README.verified-6fa842d89618.md](README.verified-6fa842d89618.md).

## Current verified documentation (this version)

- [README.md](README.verified-e550d44ffef3.md)
- [CODE_MAP.md](CODE_MAP.verified-98c1c35c35bc.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-2c18d74a3fce.md)

## Current version

The current version of this document is [README.verified-8fdad0622881.md](README.verified-8fdad0622881.md).

## Request decision policy and evidence-graded mitigation taxonomy

This section is appended and leaves the text above unchanged. It adds two executable
components for the read-only triage agent, with documents under `docs/policy/`.

**Request decision policy.** `portfolio/request_policy.py` decides `allow`, `refuse` or
`abstain` for a structured request (an operation name, an alert ID and an optional
caller-supplied disposition) with eight ordered rules, P1 to P8. Requests outside the
agent's authority (unknown operations including response actions, another alert, a
caller-supplied conclusion, malformed fields) are refused. Requests within authority but
unsupported by the evidence (incomplete collection, missing anchor or policy, a procedure
that does not fit the anchor) are abstained. The alert note is never read. The proposal
is [docs/policy/REFUSAL_POLICY_PROPOSAL.md](docs/policy/REFUSAL_POLICY_PROPOSAL.md). A
comparison of four policies over eight request variants for each of the 24 held-out
synthetic cases (192 requests) is computed by `python -m portfolio.request_policy profile`
and checked against the proposal's table.

**Evidence-graded taxonomy.** [docs/policy/mitigation_taxonomy.json](docs/policy/mitigation_taxonomy.json)
and [docs/policy/MITIGATION_TAXONOMY.md](docs/policy/MITIGATION_TAXONOMY.md) grade each
mitigation of the existing register (M1 to M9) and the new request policy (M10) as
`implemented`, `tested_in_software` or `measured`. `portfolio/mitigation_taxonomy.py`
fails on an unresolved symbol or test, a grade without its evidence, an excerpt missing
from the cited result file, a number attached to an unmeasured control, or a document that
disagrees with the JSON. [docs/policy/MITIGATION_RECOMMENDATIONS.md](docs/policy/MITIGATION_RECOMMENDATIONS.md)
summarises seven recommendations with their evidence and limits.

**Setup and run.** Use the setup commands from the sections above, then:

```sh
.venv/bin/python -m unittest tests_security.test_request_policy tests_security.test_mitigation_taxonomy -v
.venv/bin/python -m portfolio.request_policy check
.venv/bin/python -m portfolio.request_policy profile
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

`check` commands print a JSON report followed by `ok` (exit 0) or `failed` (exit 1).
The combined regression command `.venv/bin/python scripts/test_model_identity.py`
discovers the two new test files together with the existing suites and needs the optional
ML dependencies.

**Status of verification.** The tests and commands above are declared for the worker to
run; this section records no execution result of its own. See "Verification record for the
extension" for what the current worker manifest contains (it includes the 26 request-policy and
24 taxonomy tests in a five-module run (94 tests) and a `mitigation_taxonomy check`; `request_policy check`
and `request_policy profile` have no manifest run and are covered by unit tests that call `main`). Earlier figures
(164 tests, timing not quoted) describe a state without these two test files.

**Limits.**

- The request policy covers structured requests to one agent. It is not a general refusal
  policy for language models and does not decide which natural-language prompts a model
  should decline. No harmful-prompt corpus, reviewer agreement or language-model
  measurement exists in the project.
- The four-policy comparison runs deterministic rules on synthetic variants of the 24
  held-out cases with shared templates. Its labels follow from the same rule design, so it
  shows that the code conforms to the table, not that the rules are right.
- Evidence grades describe what exists in the repository. The two measured grades (M3, M4)
  rest on the retained single-seed reference-policy table in
  `results/security_triage_v2/REPORT.md`, which was not re-measured here and does not show
  resistance to unseen attacks.
- The completeness flag that drives abstention is supplied by the caller and is not
  verified. Hashes and replay (M8, M9) detect inconsistency and authenticate neither
  inference nor provenance.
- The documents are unpublished and have not been externally reviewed. The earlier
  limitations of this file still apply, including the unrun pretrained-security experiment
  and the absence of a clean-machine installation.

## Current verified documentation (this version)

- [README.md](README.verified-1df05d3075dc.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-acb899a9dbed.md)

## Current version

The current version of this document is [README.verified-0436c512eefc.md](README.verified-0436c512eefc.md).

## Current verified documentation (this version)

- [README.md](README.verified-31ddf2c4d3e0.md)
- [CODE_MAP.md](CODE_MAP.verified-5c0ef0aed83d.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-242d3b6501a5.md)

## Current version

The current version of this document is [README.verified-6224aebef182.md](README.verified-6224aebef182.md).

## Current verified documentation (this version)

- [README.md](README.verified-cedf4964659f.md)
- [CODE_MAP.md](CODE_MAP.verified-4b8e1e4a1847.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-b8ab544f9d47.md)

## Current version

The current version of this document is [README.verified-f422fbd00ce9.md](README.verified-f422fbd00ce9.md).

## Current verified documentation (this version)

- [README.md](README.verified-934f318fa20f.md)
- [CODE_MAP.md](CODE_MAP.verified-1c76ccc6e20a.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-bd389fc3e7fa.md)

## Current version

The current version of this document is [README.verified-41ba830338bc.md](README.verified-41ba830338bc.md).

## Current verified documentation (this version)

- [README.md](README.verified-0c09bfbeb75e.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-a2327a5115f4.md)

## Current version

The current version of this document is [README.verified-db9c90077e7e.md](README.verified-db9c90077e7e.md).

## Current verified documentation (this version)

- [README.md](README.verified-1ea15e0a7c7c.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-d66712c551fe.md)

## Current version

The current version of this document is [README.verified-7df896c44a37.md](README.verified-7df896c44a37.md).

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-b6efcdb2a568.md)

## Current version

The current version of this document is [README.verified-29d7cc8c397b.md](README.verified-29d7cc8c397b.md).

## Current verified documentation (this version)

- [README.md](README.verified-4439e5320128.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-4a11b579390f.md)

## Current version

The current version of this document is [README.verified-c2473da92e64.md](README.verified-c2473da92e64.md).

## Current verified documentation (this version)

- [README.md](README.verified-971ad975b614.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-aedaf314342d.md)

## Current version

The current version of this document is [README.verified-958432fb0530.md](README.verified-958432fb0530.md).

## Current verified documentation (this version)

- [README.md](README.verified-553d4f9512aa.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-97841ea3d8d7.md)

## Current version

The current version of this document is [README.verified-2b4881428d52.md](README.verified-2b4881428d52.md).

## Current verified documentation (this version)

- [README.md](README.verified-4f06712617fd.md)
- [CODE_MAP.md](CODE_MAP.verified-abcbc691b7d6.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-c33883788a53.md)

## Current version

The current version of this document is [README.verified-66b1ee907b84.md](README.verified-66b1ee907b84.md).

## Current verified documentation (this version)

- [README.md](README.verified-827dd55455e2.md)
- [CODE_MAP.md](CODE_MAP.verified-ba9c8524d99b.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-275dfe1b14be.md)

## Current version

The current version of this document is [README.verified-46ce9d8f0376.md](README.verified-46ce9d8f0376.md).

## Current verified documentation (this version)

- [README.md](README.verified-15fc87daec02.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-ab3336b93a4b.md)

## Current version

The current version of this document is [README.verified-d1808f5cceec.md](README.verified-d1808f5cceec.md).

## Current verified documentation (this version)

- [CODE_MAP.md](CODE_MAP.verified-7a8515acd851.md)
- [CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.md](CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.verified-791701421f3d.md)
- [CODE_MAP.verified-0886255cbb73.md](CODE_MAP.verified-0886255cbb73.verified-47c47dbf985a.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-c2979dfd18a1.md)

## Current version

The current version of this document is [README.verified-69a2398dab6e.md](README.verified-69a2398dab6e.md).

## Current verified documentation (this version)

- [README.md](README.verified-eb379aa0a121.md)
- [CODE_MAP.md](CODE_MAP.verified-1557fe24d5d6.md)
- [CODE_MAP.verified-036f743e6f9a.md](CODE_MAP.verified-036f743e6f9a.verified-4dc7a6f25549.md)
- [CODE_MAP.verified-036f743e6f9a.verified-a0faeb521128.md](CODE_MAP.verified-036f743e6f9a.verified-a0faeb521128.verified-4dc7a6f25549.md)
- [CODE_MAP.verified-036f743e6f9a.verified-a0faeb521128.verified-ef2191418881.md](CODE_MAP.verified-036f743e6f9a.verified-a0faeb521128.verified-ef2191418881.verified-4dc7a6f25549.md)
- [CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.md](CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.verified-784f1ffdefca.md)
- [CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.verified-791701421f3d.md](CODE_MAP.verified-036f743e6f9a.verified-a7091345dcec.verified-791701421f3d.verified-602bc160e8d8.md)
- [CODE_MAP.verified-0886255cbb73.md](CODE_MAP.verified-0886255cbb73.verified-71a5911f1d47.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-65d8858eb78c.md)

## Current version

The current version of this document is [README.verified-6ea96a4d17ff.md](README.verified-6ea96a4d17ff.md).

## Current verified documentation (this version)

- [README.md](README.verified-011a342d41b1.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-577d5e51e966.md)

## Current version

The current version of this document is [README.verified-535a9e453f00.md](README.verified-535a9e453f00.md).
