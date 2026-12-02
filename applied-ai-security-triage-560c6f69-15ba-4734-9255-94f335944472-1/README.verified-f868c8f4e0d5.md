# Applied AI Security Triage: policy memo and threat model extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, and how abstention differs from a refusal policy. This extension adds a written policy memo, an executable threat and mitigation register, and a consistency checker to the existing Applied AI Security Triage project, so that written claims stay tied to the repository.

## What it does

Applied AI Security Triage extension: an executable threat and mitigation register (six threats, eight failure modes, nine typed mitigations, five deterministic probes against the real investigation code), a bounded policy memo, and a checker that fails when the memo's citations, tables or numbers drift from the repository. It also computes a three-policy abstention comparison on 24 held-out synthetic cases. The comparison is an analogy for refusal trade-offs, not a refusal policy or a language-model measurement. The latest standard-library validation passed 40 tests, byte-compilation and the memo check. The full PyTorch/Transformers suite was not run in that validation.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect) for the prompt-injection and evidence-boundary behaviour of one triage workflow. 2) Tie each entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown or unused. 3) Run five deterministic probes against the real investigation code. 4) Write a bounded policy memo (docs/POLICY_MEMO.md) with a qualitative case comparison, six recommendations and explicit limits. 5) Check automatically that the memo's citations, tables and numbers match the register and a computed comparison of three abstention decision rules on the 24 held-out synthetic cases. 6) Leave existing source, tests, results and earlier Markdown lines unchanged.

## Solution and technologies

Additive, standard-library-only modules. portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register, five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) and a CLI (check, render). A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. portfolio/policy_memo.py adds check_memo, which compares the memo with the register and with computed numbers, and abstention_profile and score, which count correct, unsupported-answer, over-abstention and wrong decisions for three policies. The three policies are evidence-contract abstention, ignoring unmet preconditions and always abstaining. Its CLI offers check and profile. docs/POLICY_MEMO.md is the memo, and docs/application-d3322158.md is the supporting research note. Tests are in tests_security/test_threat_model.py and tests_security/test_policy_memo.py. They reuse the existing prepare_observation, investigate and RulePlanner code and the existing synthetic dataset builder.

Python · unittest · Markdown

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Latest validation (standard-library path, .venv created with --system-site-packages, no packages installed):
- Tests: python -m unittest tests_security.test_threat_model tests_security.test_policy_memo -v ran 40 tests in 0.575 s, OK, exit 0. This covers RegisterTests, ProbeTests, CommandAndNoteTests, MemoConsistencyTests, CommandTests and ProfileTests.
- Build: python -m compileall -q portfolio tests_security exited 0 with empty output.
- Documented run: python -m portfolio.policy_memo check exited 0 and printed empty memo_problems and register_problems, scope triage_abstention_analogy_only, and ok.

Abstention-policy comparison, newly computed by portfolio/policy_memo.py. It covers the 24 held-out synthetic cases of the existing dataset builder (9 expect abstention) and uses deterministic rule-based decision functions with independent labels. There are no seeds, no training and no confidence intervals. The evidence-contract policy is the reference, and the other two are ablations of it.

| Policy | Cases / correct / unsupported answers / over-abstentions / wrong |
|---|---|
| Evidence-contract abstention | 24 / 24 / 0 / 0 / 0 |
| Ignoring unmet preconditions | 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases) |
| Always abstaining | 24 / 9 / 0 / 15 / 0 |

The checker verifies that the memo's table equals this computed profile. A test that patches out the precondition check confirms the profile degrades. The comparison is an analogy for over- and under-refusal trade-offs. It is not a refusal policy and not a language-model measurement.

Inherited, not re-measured here: results/security_triage_v2 (single seed, reference rank-2 linear policy, not an LLM, 32 train, 16 validation and 24 held-out synthetic cases with templates shared across splits) records adapted and rule policies at 24/24 grounded-correct and 9/9 correct abstentions, and the untrained base at 6/24 with 18 plans rejected. Adaptation only tied the rule control. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

Earlier runs, labelled historical and not re-executed here: the README records a threat-model CLI run (six threats, five passing probes, no register problems) with a 142-test combined command, and a later 164-test combined run with a wheel build. The latest validation did not execute the combined command or the threat_model CLI directly. The CLI is covered only through CommandAndNoteTests.

## Scope and limitations

The memo and the abstention comparison cover one synthetic triage workflow with a deterministic rule planner, templates shared across splits and a small held-out set of 24 cases. They say nothing about language-model behaviour, refusal of dangerous prompts or generalization.

There is no formal qualitative method (interviews, coding), no refusal-policy proposal, no taxonomy of dangerous AI capabilities, no modelling of cyber-capable model harm, no publication or customer delivery, and no evidence of ongoing literature tracking.

The checker confirms consistency between the memo and the repository, not that the analysis is correct. The memo has had no external review.

Probes are deterministic fixtures, not a prompt-injection benchmark. hostile_note and evidence_aliasing have no control-removal test, and T6 (model-input drift) has no probe and relies on the existing identity tests. Collection completeness is a caller assertion that the executor cannot verify.

The latest validation covered only the standard-library path (40 tests, compileall, memo check). The full suite scripts/test_model_identity.py, which needs PyTorch and Transformers, is documented but was not run in this validation. The earlier 142- and 164-test figures in the README were not re-executed.

The retained 24/24 result is a single-seed reference linear policy on synthetic data and only ties the rule baseline. The full pretrained-security experiment remains unrun. A clean-machine installation has not been established, and no GPU, edge, power or Windows measurements exist.

The memo and probes cite modules (security_triage.py, security_data.py and others) whose source was not part of the evidence supplied for this card. Their existence is established by the passing checker and tests, not by inspected source.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
