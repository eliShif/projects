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

**What it adds.** Executable threat model and failure/mitigation taxonomy for an evidence-bounded LLM security-triage workflow in Python. It holds six threats, eight failure modes and nine typed mitigations (prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files. A validator rejects missing or unused references. Five deterministic probes run the real investigation code on a hostile note, an out-of-contract plan, out-of-scope events, an incomplete collection and evidence mutation. Tests disable the matching control for three of the five probes (`plan_escape`, `scope_leakage`, `unsupported_negative`) and check that each probe then fails; `hostile_note` and `evidence_aliasing` have no control-removal test. A CLI (`python -m portfolio.threat_model check|render`) reported six threats, five passing probes and no register problems in an earlier worker run whose output is not retained in this validation's artifacts. The command-line behaviour is covered by tests (see the policy memo section below for the validated run). A written research note explains the scope, including that abstention is an evidence contract and not a refusal policy. The probes are fixtures on synthetic data. They are not a prompt-injection benchmark, they add no performance measurements, and the project does not cover cyber-capable model harm.

**Goals.** 1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine mitigations (M1-M9, each typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run executable probes against the real investigation code, not mock logic. 4) Document the scope in a written research note, including the difference between abstention as an evidence contract and a refusal policy. 5) Add no new performance claims and leave existing code, tests and results unchanged. Markdown edits correct stale validation wording, technology and standard-library wording and table formatting, and add clarification sections.

**Design.** `portfolio/threat_model.py` holds the closed registers (`FAILURE_MODES`, `MITIGATIONS`, `THREATS`, `SCOPE_LIMITS`) and `validate_register`. The validator returns a list of problems and checks that cited symbols, test methods and result files exist, that codes resolve, that no taxonomy entry is unused, that mitigation kinds are known, that residual-risk text is present and that the root is not empty. Five probes (`hostile_note`, `plan_escape`, `scope_leakage`, `unsupported_negative`, `evidence_aliasing`) call the existing `prepare_observation`, `investigate` and planner code from `portfolio/security_triage.py` on crafted inputs derived from the existing dataset builder. A crashing probe counts as failed. The `plan_escape` probe includes a valid plan as a positive control. The CLI `python -m portfolio.threat_model check|render` validates the register, runs the probes and prints a JSON report followed by `ok` or `failed` (exit 1 on failure). `render` prints the register as Markdown. The written note `docs/application-d3322158.md` covers the threat model, taxonomy, abstention reasons, retained results and limits. Tests in `tests_security/test_threat_model.py` (RegisterTests, ProbeTests, CommandAndNoteTests) cover the register, probes and command. The probe tests patch the plan validator, JSON parser, retrieval and abstention logic to check that the `plan_escape`, `scope_leakage` and `unsupported_negative` probes fail when their control is removed. T6 (model-input drift) has no probe and is covered by the existing identity tests (M8 protocol-bound hashes, M9 artifact replay).

**Technologies.** Python (standard library) · unittest. The two new modules and their tests import only the standard library and the repository's own modules; this was not checked in an environment without PyTorch. Transformers, safetensors and PEFT belong to the pre-existing identity and tensor suites run by the combined regression command.

**Setup and run.**

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --disable-pip-version-check install 'setuptools>=77' wheel
.venv/bin/python -m pip --disable-pip-version-check install -r requirements.txt
.venv/bin/python -m pip --disable-pip-version-check install -r requirements-identity-validation.txt
.venv/bin/python -m portfolio.threat_model check
```

**Results.** Reported by an earlier worker run on CPU (PyTorch 2.15.0+cpu), with no retained record in this validation's artifacts: `python -m portfolio.threat_model check` exited 0 and printed six threats, scope `triage_prompt_injection_only`, all five probes true (evidence_aliasing, hostile_note, plan_escape, scope_leakage, unsupported_negative), an empty `register_problems` list and `ok`. The same earlier report quoted a combined regression run ("Ran 142 tests ... OK", exit 0); that figure is unrecorded in this validation's artifacts. The validated run is described in the policy-memo section below. These are implementation and consistency checks. The probes add no performance measurements and are not a prompt-injection benchmark. The note retains one earlier measurement from `results/security_triage_v2/REPORT.md`; it was not re-measured here. Setup: a reference linear policy (not an LLM; rank-2 update of a seeded linear classifier), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases, 9 of which expect abstention). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 plans rejected by the executor. These numbers do not show general prompt-injection resistance, and they do not describe pretrained or LoRA language-model behaviour. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised in this card.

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

**Setup and run.** Use the setup commands from the threat-model section above (virtual environment with `--system-site-packages`, then the three `pip install` commands), then:

```sh
.venv/bin/python -m unittest tests_security.test_policy_memo -v
.venv/bin/python -m portfolio.policy_memo check
.venv/bin/python -m portfolio.policy_memo profile
.venv/bin/python scripts/test_model_identity.py
```

`check` prints a JSON report and `ok` (exit 0), or `failed` (exit 1) when the memo or register is inconsistent. `profile` prints the three-policy comparison.

**Results.** The latest validation ran on CPU (PyTorch 2.15.0+cpu). The focused command `python -m unittest tests_security.test_threat_model tests_security.test_policy_memo -v` ran 40 tests (18 threat-model and 22 policy-memo) and passed (exit 0). The wheel build succeeded (exit 0), and `python -m portfolio.policy_memo check` exited 0 with empty `memo_problems` and `register_problems`. The combined command `scripts/test_model_identity.py` was not run in this validation; the 164-, 142- and 124-test figures quoted elsewhere in this repository are historical and are not backed by this validation's artifacts.

Abstention-policy comparison on the 24 held-out synthetic cases (9 expect abstention), as (cases / correct / unsupported answers / over-abstentions / wrong):

| Policy | Result |
|---|---|
| Evidence-contract abstention | 24 / 24 / 0 / 0 / 0 |
| Ignoring unmet preconditions | 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases) |
| Always abstaining | 24 / 9 / 0 / 15 / 0 |

The checker verifies that the memo's table equals this computed profile; the counts are a descriptive comparison of decision rules, not a seeded experiment.

**Limitations.** The comparison uses a deterministic rule planner on synthetic data with shared templates, so it says nothing about language-model behaviour, refusal of dangerous prompts or generalization. The memo is unpublished and has no external review, uses conceptual analysis rather than interviews or coding, and its literature pointer is motivation only. The checker confirms consistency between memo and repository, not that the analysis is correct. The earlier limitations above (unrun pretrained-security experiment, no clean-machine installation, caller-asserted collection completeness) still apply.

Note on the generated footer below: `README.verified-3e752542705c.md` is an extension-only snapshot kept for history. This README remains the complete project document (full description, results, limitations and run instructions above).

## Current verified documentation (this version)

- [README.md](README.verified-97477bdc8b19.md)
- [CODE_MAP.md](CODE_MAP.verified-036f743e6f9a.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-5e87649386bd.md)

## Current version

The current version of this document is [README.verified-3e752542705c.md](README.verified-3e752542705c.md).

## Current verified documentation (this version)

- [README.md](README.verified-642ff7e27add.md)
- [CODE_MAP.md](CODE_MAP.verified-58c4d01617f1.md)
- [docs/application-d3322158.md](docs/application-d3322158.verified-c90bfc77b0cc.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-0e140355fc07.md)

## Current version

The current version of this document is [README.verified-db835dc283ba.md](README.verified-db835dc283ba.md).

## Current verified documentation (this version)

- [README.md](README.verified-2e4f1bd1e83a.md)
- [CODE_MAP.md](CODE_MAP.verified-afc0e82561d3.md)
- [CODE_MAP.verified-036f743e6f9a.md](CODE_MAP.verified-036f743e6f9a.verified-a0faeb521128.md)
- [CODE_MAP.verified-58c4d01617f1.md](CODE_MAP.verified-58c4d01617f1.verified-afc0e82561d3.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-d16b90516991.md)

## Current version

The current version of this document is [README.verified-f868c8f4e0d5.md](README.verified-f868c8f4e0d5.md).

## Current verified documentation (this version)

- [README.md](README.verified-94cf88cefde6.md)
- [CODE_MAP.md](CODE_MAP.verified-46fde793e62a.md)
- [docs/application-d3322158.md](docs/application-d3322158.verified-876b2d3756cb.md)

## Current verified documentation (this version)

- [VALIDATION.md](VALIDATION.verified-925b63606391.md)

## Current version

The current version of this document is [README.verified-9acd20294b58.md](README.verified-9acd20294b58.md).

## Clarifications for the extension sections

This section was appended after review and refines the extension text above without changing it. Where it differs from an earlier statement, this section is the accurate one.

**What stayed unchanged.** The extension adds `portfolio/threat_model.py`, `portfolio/policy_memo.py`, `tests_security/test_threat_model.py`, `tests_security/test_policy_memo.py`, `docs/POLICY_MEMO.md` and `docs/application-d3322158.md`. Goal 5 of the threat-model section applies to code, tests and results: no existing module, test or result file was modified. Markdown files were edited: the edits correct stale "latest/most recent" validation wording, technology and standard-library wording and table formatting, and add clarification sections.

**Technologies of the extension.** The two new modules and their tests use standard-library Python and `unittest`, plus the repository's own triage and data modules. They are written to import only the standard library and the repository's own modules, so they are not expected to need PyTorch, Transformers, safetensors or PEFT. This was not verified in a torch-free environment: the validation host had CPU PyTorch 2.15.0+cpu installed. The ML stack is needed for the combined regression command `scripts/test_model_identity.py`, which runs the pre-existing identity and tensor suites.

**Recorded and unrecorded runs.** The recorded results for this extension are:

- the focused 40-test run of the two new test modules (18 threat-model and 22 policy-memo tests), which passed;
- the wheel build, which succeeded;
- `python -m portfolio.policy_memo check`, which exited 0.

A 164-test combined run (124 earlier tests plus the 40 new ones) is quoted in earlier documentation. It is historical and is not backed by this validation's artifacts, which contain only the three runs above.

The "Ran 142 tests" figure, the standalone `python -m portfolio.threat_model check` output described above, and any timing quoted for the combined command come from earlier runs with no retained record in this repository. Treat them as unrecorded. The command-line behaviour of `threat_model check` is covered by `test_check_command_succeeds_and_prints_ok` and `test_check_command_fails_for_a_workspace_without_the_cited_files` in `tests_security/test_threat_model.py`.

**Setup and verification commands.** These are the commands used for the focused verification path:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m unittest tests_security.test_threat_model tests_security.test_policy_memo -v
.venv/bin/python -m pip --isolated --disable-pip-version-check wheel --no-index --no-cache-dir --no-build-isolation --no-deps --wheel-dir dist .
.venv/bin/python -m portfolio.policy_memo check
```

The offline install needs `setuptools` in the system site-packages. `requirements.txt` and `requirements-identity-validation.txt` both exist in the repository. Installing them needs network access and is optional. It is relevant only to the combined regression command. The earlier threat-model setup block uses those network installs, and its steps were not part of the focused run recorded above.

**Which document is current.** `README.md` is the complete, current project document. The repeated "Current verified documentation" and "Current version" footers above are generated pointers to snapshot files in `README.verified-*.md`, `CODE_MAP.verified-*.md`, `docs/application-d3322158.verified-*.md` and `VALIDATION.verified-*.md`. They are kept for history and do not name separate current versions. Use the repository root files for review.

**Unchanged limits.** The probes and the abstention comparison use small synthetic data and shared templates, and they measure no language model. Abstention is an evidence contract, not a refusal policy. The memo is unpublished and uses conceptual analysis, not interviews or coding. It has no dangerous-capability taxonomy and does not model harm from cyber-capable models. The full pretrained-security experiment remains unrun, and no clean-machine installation has been established.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
