# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, and whether those controls still exist in the code. A written policy analysis also tends to drift away from the code and numbers it cites. This component gives one existing triage workflow a scoped, executable threat model and a policy memo that is checked against the repository.

## What it does

Executable threat model and policy memo for an evidence-bounded LLM security-triage workflow, written in Python and checked with unittest. A register of 6 threats, 8 failure modes and 9 typed mitigations is validated against the code. Five deterministic probes run the real investigation logic, and three have control-removal tests. A checker confirms that the policy memo's citations, tables and numbers match the register and a computed comparison of three abstention rules on 24 synthetic held-out cases (24/24 correct for evidence-contract abstention, 21 correct with 3 unsupported answers when preconditions are ignored, 9 correct with 15 over-abstentions when always abstaining). The latest validation passed 40 focused tests, the wheel build and the memo check. The comparison is an analogy and not a refusal policy or a language-model measurement.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine mitigations (M1-M9, typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run deterministic probes against the real investigation code, not mock logic, and show for three of the five probes that the probe fails when its control is removed. 4) Write a policy memo (threat and control tables, qualitative case comparison, six recommendations, limits) and check its paths, symbols, table rows and numbers against the register and a computed comparison. 5) Compare three abstention decision rules (evidence-contract abstention, ignoring unmet preconditions, always abstaining) on the 24 held-out synthetic cases, counting unsupported answers and over-abstentions separately, as an analogy for refusal trade-offs and not a refusal policy. 6) Add no new performance claims and leave existing code, tests and results unchanged. Earlier Markdown validation wording that became stale is corrected in the documentation patches, not by changing code.

## Solution and technologies

portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing). The probes call the existing prepare_observation, investigate and planner code on crafted inputs derived from the existing dataset builder; a crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. The CLI `python -m portfolio.threat_model check|render` validates the register, runs the probes and prints a JSON report followed by ok or failed. portfolio/policy_memo.py computes abstention_profile and score for the three decision rules over the held-out split and implements check_memo, which verifies required sections, cited paths and symbols (fenced blocks ignored), threat and control tables against the register, scope-limit statements and the numeric profile rows; `python -m portfolio.policy_memo check|profile` exposes both. docs/POLICY_MEMO.md is the memo and docs/application-d3322158.md is the research note. Tests are in tests_security/test_threat_model.py and tests_security/test_policy_memo.py. The two modules are written to import only the Python standard library; this was not verified in a torch-free environment, because the validation environment had CPU PyTorch 2.15.0+cpu installed. Existing code, tests and results are unchanged. Markdown edits only correct the stale 'latest/most recent' validation wording; generated *.verified-*.md snapshots are left as they are.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Latest validation (CPU host with PyTorch 2.15.0+cpu installed): the focused test command ran 40 tests (18 threat-model, 22 policy-memo), all OK, exit 0. The wheel build exited 0. `python -m portfolio.policy_memo check` exited 0 and printed empty memo_problems and register_problems, scope triage_abstention_analogy_only, and ok.

Abstention-rule comparison (computed by code; method: three decision rules applied by a deterministic rule planner to the 24 held-out synthetic cases of the existing dataset builder, 9 of which expect abstention; baselines are the other two rules; single deterministic evaluation, templates shared across splits). Columns: cases / correct / unsupported answers / over-abstentions / wrong.
- Evidence-contract abstention: 24 / 24 / 0 / 0 / 0.
- Ignoring unmet preconditions: 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases).
- Always abstaining: 24 / 9 / 0 / 15 / 0.
These counts describe decision rules on synthetic data. They are not accuracy for a language model, not a refusal-policy evaluation and do not show generalization. The checker confirms that the memo table equals this computed profile.

Probe outcomes: all five probes pass on the current code (checked by the test suite); three have control-removal tests (plan_escape, scope_leakage, unsupported_negative). These are implementation and consistency checks, not a prompt-injection benchmark and not performance measurements. Earlier experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

## Scope and limitations

Probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) with templates shared across splits and a deterministic rule planner. They are not a prompt-injection benchmark and give no evidence of general robustness or language-model behaviour.

Abstention here is an evidence contract, not a refusal policy; no refusal-policy proposal is made. The 'ignoring preconditions' and 'always abstaining' rules are baselines defined in the memo, not policies observed in practice.

The threat model covers prompt-injection and evidence-boundary failures of one triage workflow only. It does not model harm from cyber-capable models and has no taxonomy of dangerous AI capabilities.

T6 (model-input drift) has no probe and is covered only by existing identity tests; hostile_note and evidence_aliasing have no control-removal test.

The checkers confirm consistency between memo, register and repository, not that the analysis is correct. The memo is unpublished, has had no external review, uses conceptual comparison rather than interviews or coding, and its literature section is a static pointer used as motivation.

Standard-library-only import for the two modules was not verified in a torch-free environment.

The documentation patches were proposed after the latest validation and have not been re-validated; the focused tests and memo check need one re-run after they are applied.

`python -m portfolio.threat_model check` was not run directly in the latest validation (a test calls its main()); the earlier recorded 142- and 164-test runs of the combined command were not repeated.

The full pretrained-security research experiment remains unrun, and no GPU, edge, power or Windows measurements exist.

An independent clean-machine installation has not been established; the install used a system-site-packages virtual environment, offline flags and existing packages.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
