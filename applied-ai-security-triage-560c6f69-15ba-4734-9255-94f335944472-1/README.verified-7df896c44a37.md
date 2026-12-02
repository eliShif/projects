# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text such as alert notes and event strings, then produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, whether the controls still exist in the code, and how an agent should decide between allowing, refusing and abstaining on a structured request. This extension adds checkable policy and threat-model artifacts to the existing Applied AI Security Triage workflow. It covers one synthetic, defensive, read-only triage agent. It does not cover harm from cyber-capable models or natural-language prompt refusal.

## What it does

Additive extension of the Applied AI Security Triage project that adds four checkable policy components for a synthetic, defensive, read-only triage agent. They are an executable threat register (6 threats, 8 failure modes, 9 typed mitigations, 5 probes run against the real investigation code), an abstention-policy memo with a three-policy comparison on 24 held-out synthetic cases, an ordered allow/refuse/abstain request policy (rules P1-P8) compared over 192 synthetic request variants, and an evidence-graded mitigation taxonomy (implemented, tested_in_software, measured). Checkers resolve cited symbols, tests, result files and excerpts, and fail on drift between documents, JSON and code. Worker validation passed: 87 focused tests with exit 0, a wheel build with exit 0, and a standalone mitigation_taxonomy check with exit 0 (10 controls, 2 measured, no problems). The two measured grades rely on a retained single-seed reference-linear-policy result that was not re-measured. The project is not a prompt-injection benchmark, a language-model measurement, a refusal policy for natural-language prompts or a taxonomy of dangerous AI capabilities.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files. Fail when a reference is missing, unused or empty. 2) Run deterministic probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases in a memo whose numbers and tables are checked against code. 4) Define ordered allow/refuse/abstain rules P1-P8 for structured agent requests and compare four policies over 192 synthetic request variants. 5) Grade each mitigation as implemented, tested_in_software or measured, and reject unsupported grades, numbers on unmeasured controls and document drift. 6) Add no new model-quality claims and leave existing modules, tests and results unchanged.

## Solution and technologies

Four additive Python modules, standard-library only by source reading, each with a unittest file in tests_security/. They import the existing triage, dataset and register code and change none of it.
- portfolio/threat_model.py: closed registers FAILURE_MODES, MITIGATIONS, THREATS and SCOPE_LIMITS, plus validate_register. Five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call the real prepare_observation and investigate code. A crashing probe counts as failed. CLI: `python -m portfolio.threat_model check|render`.
- portfolio/policy_memo.py: abstention_profile scores three policies (evidence-contract abstention, ignoring preconditions, always abstaining) on 24 held-out synthetic cases. check_memo verifies docs/POLICY_MEMO.md paths, symbols, tables and numbers against code.
- portfolio/request_policy.py: RULES P1-P8 and decide return allow, refuse or abstain from request fields and the prepared observation, never reading the alert note. Non-allowed requests are also pushed through the unchanged executor and must yield no citations and no response actions. request_profile compares four policies on 192 variants. check_proposal verifies docs/policy/REFUSAL_POLICY_PROPOSAL.md.
- portfolio/mitigation_taxonomy.py: check_taxonomy validates docs/policy/mitigation_taxonomy.json (M1-M10) against the register. It resolves symbols and tests, requires a verbatim excerpt from a result file for the measured grade, and rejects numbers on unmeasured controls. check_document keeps MITIGATION_TAXONOMY.md in step with the JSON.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

All figures describe software checks and descriptive computations on synthetic data, not model quality.
- Worker validation of the extension: four test modules ran 87 tests, exit 0 (0.519 s). The wheel build exited 0. `python -m portfolio.mitigation_taxonomy check` exited 0 and reported 10 graded controls (0 implemented, 8 tested_in_software, 2 measured) with no taxonomy problems.
- Abstention-policy comparison on the 24 held-out synthetic cases (9 expect abstention), as cases / correct / unsupported answers / over-abstentions / wrong: evidence-contract abstention 24/24/0/0/0; ignoring unmet preconditions 24/21/3/0/0 (the three unsupported answers are the incomplete-collection cases); always abstaining 24/9/0/15/0. This is a deterministic rule planner, not a seeded experiment, and the memo checker confirms the memo table equals this computed profile.
- Request policy: 192 synthetic request variants (8 per held-out case) scored for four policies. Labels follow from the same rule design, so the comparison shows conformance of code to the documented table, not that the rules are correct.
- Only two controls (M3, M4) are graded measured. They rest on a retained, not re-measured, single-seed reference-linear-policy result (rank-2 update of a seeded linear classifier, not an LLM) in results/security_triage_v2/REPORT.md. Synthetic data, templates shared across splits, 24 held-out cases: adapted and rule arms each 24/24 grounded-correct and 9/9 correct abstentions; untrained base 6/24 with 18 rejected plans. Adaptation only tied the rule control, and this does not show resistance to unseen attacks.
- Combined regression command `.venv/bin/python scripts/test_model_identity.py`: its saved baseline output for this state reports 211 tests and OK. Timing is not quoted because it varies between runs and hosts. It was not re-run in this card's validation.
- Other repository experiments keep their own reports and negative findings, linked from HISTORY.md, and are not summarized here.

## Scope and limitations

Scope is prompt injection and evidence boundaries of one synthetic, defensive, read-only triage workflow. It does not model harm from cyber-capable models and is not a taxonomy of dangerous AI capabilities.

The request policy covers structured requests to one agent. It is not a refusal policy for natural-language prompts. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

The probes and policy comparisons use small synthetic data with shared templates. The probes are not a prompt-injection benchmark and establish no general injection resistance or isolation of arbitrary Python plugins.

Control-removal tests exist for only three of five probes (plan_escape, scope_leakage, unsupported_negative). hostile_note and evidence_aliasing have none, and T6 (model-input drift) has no probe and relies on the existing identity tests.

Only two controls (M3, M4) are graded measured. They rest on a retained single-seed reference-linear-policy table that was not re-measured here, and they do not describe a pretrained or LoRA model.

Hashes and artifact replay detect inconsistency. They are not signatures or locks and do not authenticate historical inference. The completeness flag that drives abstention is caller-asserted.

Only `portfolio.mitigation_taxonomy check` was run standalone. The other three check commands are covered only by unit tests that call main.

The combined 211-test command is cited from its saved baseline output and was not re-run for this card. The focused command is kept separate because an earlier attempt hit a 300 s command limit.

The documents are unpublished project writing samples with no external review. No publication, ongoing policy tracking, interviews or professional analyst experience is evidenced.

A clean-machine installation is not established. The environment reused system packages and installed CPU PyTorch. The extension modules are believed to need only the standard library, but this was read from source and not confirmed by a run without PyTorch. The wheel build needs setuptools already present.

Pre-existing generated *.verified-* snapshot files remain in the repository. One snapshot, README.verified-0c09bfbeb75e.md, still carries a superseded timing figure; the repository-root files are authoritative.

Historical input: an earlier attempt of this extension timed out at 300 s on a combined command, and earlier documentation quoted test counts and timings (40, 164, 167.813 s, 208.282 s, 200.077 s) that no current record backs. These are not current facts.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
