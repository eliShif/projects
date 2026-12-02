# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit, checkable threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, which requests an agent should allow, refuse or abstain on, and whether written security claims still match the code. This component extends the Applied AI Security Triage project with executable threat-modelling, policy and mitigation-grading artifacts for that one synthetic workflow.

## What it does

Executable threat model, request decision policy and evidence-graded mitigation taxonomy for an evidence-bounded AI security-triage agent (Python, standard library, synthetic data). It links six threats, eight failure modes and nine mitigations to real code and tests, runs five probes against the live investigation code, compares three abstention policies on 24 held-out cases, defines allow/refuse/abstain rules for structured requests, and checks written documents against computed values. The latest worker run passed 87 focused tests, built a wheel and ran the taxonomy check. Scope is defensive and synthetic. No language model was measured.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect) tied to real implementation symbols, tests and result files, and fail when a reference is missing, unknown or unused. 2) Run deterministic probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases and document the over-/under-abstention trade-off. 4) Specify ordered allow/refuse/abstain rules (P1-P8) for structured agent requests, with defence in depth through the unchanged executor. 5) Grade every mitigation (now M1-M10) as implemented, tested_in_software or measured, so that a number can only be attached to a control that was actually measured. 6) Keep the written documents mechanically consistent with the code, and add no new performance claims. The scope is defensive and synthetic. It is not a taxonomy of dangerous AI capabilities and not a refusal policy for natural-language prompts.

## Solution and technologies

Four standard-library Python modules sit beside the existing triage, dataset and identity code and change none of it. `portfolio/threat_model.py` holds the closed registers (`THREATS`, `FAILURE_MODES`, `MITIGATIONS`, `SCOPE_LIMITS`), `validate_register` and five probes (`hostile_note`, `plan_escape`, `scope_leakage`, `unsupported_negative`, `evidence_aliasing`) that call `prepare_observation`, `investigate` and the planners on crafted inputs. A crashing probe counts as failed. `portfolio/policy_memo.py` computes `abstention_profile` for three policies (evidence-contract abstention, ignoring preconditions, always abstaining) and `check_memo` verifies that docs/POLICY_MEMO.md cites existing files and symbols and that its tables and numbers equal the computed values. `portfolio/request_policy.py` implements ordered rules P1-P8 in `decide`, never reads the alert note, forces non-allowed requests through the unchanged executor (`run_through_executor`, `handle`), builds eight request variants per held-out case (192 requests) and compares four policies. `portfolio/mitigation_taxonomy.py` checks docs/policy/mitigation_taxonomy.json against the register: it resolves symbols and tests, requires a verbatim excerpt from a result file for the measured grade, rejects numbers on unmeasured entries and checks that the Markdown table agrees with the JSON. Each module has a `check` CLI that prints a JSON report and `ok` or `failed`. Written documents: docs/POLICY_MEMO.md, docs/policy/REFUSAL_POLICY_PROPOSAL.md, MITIGATION_TAXONOMY.md and MITIGATION_RECOMMENDATIONS.md.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Verified on the worker host (CPU PyTorch 2.15.0+cpu environment): the four-module focused test run covering the threat model, policy memo, request policy and mitigation taxonomy passed (87 tests, OK, 0.525 s). The offline wheel build succeeded (applied_ai_security_triage-0.1.0, pure Python). `python -m portfolio.mitigation_taxonomy check` exited 0 with no taxonomy problems and a grade count of 8 tested_in_software, 2 measured and 0 implemented-only controls.

Computed, descriptive outputs of deterministic rules on 24 synthetic held-out cases (9 expect abstention), checked equal to the documents by tests: evidence-contract abstention 24/24 correct with 0 unsupported answers and 0 over-abstentions; ignoring unmet preconditions 21/24 correct, with the 3 incomplete-collection cases answered without support; always abstaining 9/24 correct with 15 over-abstentions. The request-policy comparison covers 192 synthetic requests (8 variants of each of the 24 cases). Its expected labels come from the same rule design, so it shows that the code conforms to the table, not that the rules are right.

The two controls graded measured (M3, M4) rest on an inherited, not re-measured result: a seeded reference linear policy (rank-2 update, not an LLM), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation tied the rule control. The untrained base reached 6/24 with 18 plans rejected. This says nothing about pretrained or LoRA models or unseen attacks. Other repository experiments keep their own reports and are not summarised here.

## Scope and limitations

The threat model covers prompt-injection and evidence-boundary threats to one synthetic triage workflow. It does not model harm from cyber-capable models, and the taxonomy is not a taxonomy of dangerous AI capabilities.

The request policy decides allow, refuse or abstain for structured agent requests only. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

Only two controls (M3, M4) are graded measured, and both rest on one inherited single-seed reference-linear-policy table on synthetic data with shared templates. It was not re-measured and does not show resistance to unseen attacks or any pretrained/LoRA result.

Probes are deterministic fixtures, not a prompt-injection benchmark. `hostile_note` and `evidence_aliasing` have no control-removal test, and T6 (model-input drift) has no probe and relies on the existing identity tests.

Many tests check consistency between documents and code. They show no drift, not that the analysis is correct.

The memo, proposal and recommendations are unpublished, without external review or interviews, and the literature pointer is static. No ongoing policy tracking is evidenced.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference and are not signatures or locks. The completeness flag that drives abstention is caller-asserted.

Standalone `check` runs exist only for `portfolio.mitigation_taxonomy`; the other three `check` commands are covered by unit tests that call `main`. The 211-test combined suite is a saved baseline, not re-run here.

The environment is a system-site-packages virtual environment on a CPU host (CPU PyTorch 2.15.0+cpu). The extension modules appear to need only the standard library, but a run without PyTorch and a clean-machine installation are not established. The wheel build is offline with --no-build-isolation and needs setuptools already present.

No GPU, edge, power, Windows or live-socket measurements exist for this component.

Generated *.verified-* snapshot files are retained historical copies. Some contain superseded test counts and malformed tables, and the VALIDATION, DOCUMENTATION and HISTORY snapshot families were not audited line by line. The root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
