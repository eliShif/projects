# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, and whether the claimed controls still exist in the code. Written policy analysis of such a workflow can also drift away from the code it describes.

## What it does

Executable threat model, mitigation taxonomy and abstention-policy comparison for an evidence-bounded LLM security-triage workflow, in Python. It holds 6 threats, 8 failure modes and 9 typed mitigations validated against the code, five probes run on the real triage code, and a written policy memo whose citations, tables and numbers a checker compares with the register and a computed three-policy comparison. On 24 synthetic held-out cases the evidence-contract policy made no unsupported answers or over-abstentions, versus 3 unsupported answers when preconditions are ignored and 15 over-abstentions when always abstaining; this is an analogy, not a refusal policy or a language-model measurement. Validation: 40 focused tests passed, the wheel built, and the memo check exited 0.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine mitigations (M1-M9, each typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the Applied AI Security Triage workflow. 2) Tie every register entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run executable probes against the real investigation code on crafted hostile inputs. 4) Compare three abstention policies (evidence-contract abstention, ignoring unmet preconditions, always abstaining) on the 24 held-out synthetic cases, labelled as an analogy for over- and under-refusal trade-offs and not as a refusal policy. 5) Write a policy memo (docs/POLICY_MEMO.md) and a research note, and check the memo's citations, tables and numbers automatically against the register and the computed comparison. 6) Add no new performance claims. Existing code, tests and results are unchanged; Markdown edits correct stale validation wording, technology and standard-library wording and table formatting, and add clarification sections.

## Solution and technologies

Two Python modules that import only the standard library and the repository's own triage, data and telemetry modules. This was not checked in an environment without PyTorch: the validation host had CPU PyTorch 2.15.0+cpu installed. The extension is additive: existing code, tests and results are unchanged. Markdown files were edited to correct stale validation, technology and standard-library wording and table formatting, and to add clarification sections.

portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS) and validate_register, which returns a list of problems. It checks that cited symbols, test methods and result files exist, that codes resolve, that no taxonomy entry is unused, that mitigation kinds are known, that residual-risk text is present and that the root is not empty. Five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call prepare_observation, investigate and the planners on crafted inputs derived from the existing dataset builder. A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. The CLI `python -m portfolio.threat_model check|render` validates, probes and prints a report, or renders the register as Markdown.

portfolio/policy_memo.py provides abstention_profile and score, which count correct, unsupported-answer, over-abstention and wrong decisions for the three policies, and check_memo, which verifies required sections, cited paths and symbols (fenced blocks ignored), threat and control tables against the register, scope-limit statements and the numeric rows against the computed profile. Its CLI offers `check` and `profile`.

Tests: tests_security/test_threat_model.py (RegisterTests, ProbeTests, CommandAndNoteTests) and tests_security/test_policy_memo.py (ProfileTests, MemoConsistencyTests, CommandTests). Control-removal tests patch out the plan validator, make JSON parsing lenient, remove actor/time scoping and remove abstention logic, covering three of five probes (plan_escape, scope_leakage, unsupported_negative). hostile_note and evidence_aliasing have none, and T6 (model-input drift) has no probe and relies on the existing identity tests (M8 hashes, M9 replay).

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Validation on a CPU host (CPU PyTorch 2.15.0+cpu in a --system-site-packages virtual environment):
- The two new test modules ran 40 tests (18 threat-model, 22 policy-memo) in 0.757 s: OK, exit 0.
- The wheel applied_ai_security_triage-0.1.0 built offline (exit 0).
- `python -m portfolio.policy_memo check` exited 0 and printed empty memo_problems and register_problems, scope triage_abstention_analogy_only, and ok.

Abstention-policy comparison, computed by code on the 24 held-out synthetic cases (9 expect abstention), as cases / correct / unsupported answers / over-abstentions / wrong decisions. Method: deterministic rule planner (RulePlanner and investigate) with the decision rule varied. It is a descriptive count, not a seeded experiment, and the memo checker verifies that the memo's table equals this computed profile.
- Evidence-contract abstention: 24 / 24 / 0 / 0 / 0
- Ignoring unmet preconditions: 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases)
- Always abstaining: 24 / 9 / 0 / 15 / 0

Inherited context, not re-measured here: a retained earlier run (results/security_triage_v2/REPORT.md) of a seeded linear reference policy with a rank-2 update (not an LLM, single seed, synthetic data with templates shared across splits, 24 held-out cases) gave 24/24 grounded-correct and 9/9 correct abstentions for both the adapted arm and the rule baseline, so adaptation only tied the rule control; the untrained base reached 6/24. This says nothing about pretrained or LoRA language models.

Quoted in earlier documentation but not backed by this validation's artifacts: a 164-test combined run, a 142-test run with timing, and standalone `python -m portfolio.threat_model check` output. They are historical figures; the CLI behaviour is covered by CommandAndNoteTests.

## Scope and limitations

Probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) with shared templates. They are not a prompt-injection benchmark and give no evidence of general robustness; the comparison measures nothing about language models.

Abstention is an evidence contract, not a refusal policy. The threat model covers attacks on the triage agent only; it does not model harm from cyber-capable models and has no taxonomy of dangerous AI capabilities.

T6 (model-input drift) has no probe, and the hostile_note and evidence_aliasing probes have no control-removal test.

The checker confirms consistency between memo and repository, not that the analysis is correct. The memo is unpublished, has no external review, uses no interviews or coding, and its literature section is a static pointer used as motivation only.

The retained 24/24 result comes from a single-seed linear reference policy on synthetic data and only ties the rule baseline. The full pretrained-security experiment remains unrun.

Torch-free operation of the two new modules was not verified; the validation host had CPU PyTorch 2.15.0+cpu. The offline install needs setuptools in the system site-packages, and no independent clean-machine installation has been established.

The 164-test, 142-test and timing figures and the standalone threat_model check output quoted in earlier documentation are not backed by this validation's artifacts. Generated README/CODE_MAP footers and some generated *.verified-*.md snapshots keep superseded wording and, in two CODE_MAP snapshots, headerless table fragments; the root README.md, CODE_MAP.md and docs/application-d3322158.md are the current documents.

Collection completeness is a caller assertion, hashes are integrity checks and not signatures, and replay does not authenticate historical inference.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
