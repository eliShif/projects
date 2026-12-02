# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, and whether those controls still exist in the code. It is also unclear what abstaining or answering wrongly costs. This component adds an executable threat model, a mitigation taxonomy and a written policy memo to the existing Applied AI Security Triage workflow.

## What it does

Executable threat model, typed mitigation taxonomy and policy memo for an evidence-bounded LLM security-triage workflow in Python. It holds six threats, eight failure modes and nine mitigations tied to code and tests, five deterministic probes run against the real triage code, and a code-checked comparison of three abstention policies on 24 synthetic held-out cases. The latest validation passed 40 focused tests, a wheel build and the memo consistency check. Scope is prompt injection and evidence boundaries on synthetic data. It is not a refusal policy, a language-model measurement or a prompt-injection benchmark.

1) Register six threats (T1-T6), eight failure modes (F1-F8) and nine mitigations (M1-M9, each typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run deterministic probes against the real investigation code. 4) Write a policy memo (threat model, mitigation taxonomy, qualitative case comparison, six recommendations, limits) whose citations, tables and numbers are checked by code against the register and a computed comparison of three abstention policies. 5) State plainly that abstention here is an evidence contract and not a refusal policy, and add no new model-quality claims.

## Solution and technologies

`portfolio/threat_model.py` holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), `validate_register` and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing). The probes call the existing `prepare_observation`, `investigate` and planner code from `portfolio/security_triage.py` on crafted inputs derived from the existing dataset builder. A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. `portfolio/policy_memo.py` imports the repository's triage and data code and the new threat_model register (the identity tests and symbols are cited by name only). It provides `abstention_profile` and `score` to compare evidence-contract abstention, an ignore-preconditions variant and always-abstain on the 24 held-out synthetic cases, counting correct, unsupported-answer, over-abstention and wrong decisions. `check_memo` verifies that `docs/POLICY_MEMO.md` has the required sections, cites only existing paths and symbols, has threat and control tables matching the register, and has numbers equal to the computed profile. Both modules have a CLI (`threat_model check|render`, `policy_memo check|profile`). Implementation is Python standard library plus unittest.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Latest worker validation (CPU PyTorch 2.15.0+cpu environment, virtual environment with system site packages): the focused run of the two new test modules passed, the wheel build exited 0, and `python -m portfolio.policy_memo check` exited 0 with empty `memo_problems` and `register_problems` and scope `triage_abstention_analogy_only`.

Abstention-policy comparison (computed by `abstention_profile`; deterministic rule planner on the 24 held-out synthetic cases, 9 of which expect abstention; the evidence-contract policy is the reference). Counts are cases / correct / unsupported answers / over-abstentions / wrong:
- Evidence-contract abstention: 24 / 24 / 0 / 0 / 0.
- Ignoring unmet preconditions: 24 / 21 / 3 / 0 / 0. The three unsupported answers are the incomplete-collection cases.
- Always abstaining: 24 / 9 / 0 / 15 / 0.
This is a descriptive comparison of decision rules, not a seeded experiment. The ignore-preconditions variant also skips the planner, plan validation and snapshot isolation and clears blocked_reason, so the table does not isolate any single control (for example M4). It measures no language model.

Inherited measurement, not re-measured here (from `results/security_triage_v2/REPORT.md`): a reference linear policy (not an LLM; rank-2 update of a seeded linear classifier, single seed, step 96 of 96, synthetic data with templates shared across 32 train, 16 validation and 24 held-out cases). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 rejected plans. It says nothing about pretrained or LoRA language models and does not show general prompt-injection resistance. Other repository experiments keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

## Scope and limitations

Probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) and shared templates. They are not a prompt-injection benchmark and give no evidence of general robustness or generalization.

Abstention is an evidence contract, not a refusal policy. The comparison measures nothing about language models, prompt sets, harm models or reviewer agreement. The ignore_preconditions variant also skips the planner, plan validation and snapshot isolation, so the policy table does not isolate M4.

The threat model covers attacks on the triage agent only (prompt injection and evidence boundaries). It does not model harm from cyber-capable models and has no taxonomy of dangerous AI capabilities. T6 (model-input drift) has no probe and relies on the existing identity tests. hostile_note and evidence_aliasing have no control-removal test.

The memo is unpublished and has had no external review. It uses conceptual analysis, not interviews or coding. The literature section is a static pointer and is not ongoing tracking. The checker confirms consistency between memo and repository, not that the analysis is correct.

The retained 24/24 versus 6/24 result is inherited, single-seed, from a reference linear policy on synthetic data. It ties the rule baseline and was not re-measured. The full pretrained-security experiment remains unrun, and tiny random-model tests show integration only.

Collection completeness is a caller assertion the executor cannot verify. Hashes are integrity checks, not signatures or locks. Artifact replay checks consistency and does not authenticate historical inference.

Validation ran in a virtual environment with system site packages and CPU PyTorch 2.15.0+cpu. A clean-machine installation, running without PyTorch, and any GPU, edge, power or Windows measurement are unverified. Stray tmp*/ directories from the existing ML identity suites may remain in the project root.

The 164-test combined command (167.813 s) is quoted from an earlier review output and was not re-executed in the latest validation. `docs/application-d3322158.md`, `DOCUMENTATION.md` and `HISTORY.md` were not supplied, so they could not be patched. If they still quote that figure, they need the same relabelling as README.md and CODE_MAP.md. Generated `*.verified-*.md` snapshots still carry older counts and timings (124, 142, 164 tests; 126.676 s, 243.168 s) with no supporting artifact. The repository-root README.md and CODE_MAP.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
