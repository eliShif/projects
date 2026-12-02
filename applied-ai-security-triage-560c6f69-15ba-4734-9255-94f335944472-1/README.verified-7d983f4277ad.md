# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text such as alert notes and event strings, then produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, and whether those controls still exist in the code. Written policy analysis can drift from the code it describes. The component also needs a way to show the trade-off between answering without enough evidence and abstaining too often, without calling that a refusal policy.

## What it does

Executable threat model and typed mitigation taxonomy for an evidence-bounded LLM security-triage workflow, with five probes that run the real investigation code. It also includes a policy memo whose citations, tables and numbers are machine-checked against the register, and a deterministic three-policy abstention comparison on 24 held-out synthetic cases, framed as an analogy and not a refusal policy. The latest validation passed the 40 focused tests, the wheel build and the memo checker. The scope is limited to prompt injection and evidence boundaries in this workflow.

1) Record threats T1-T6, failure modes F1-F8 and mitigations M1-M9 (typed prevent, fail_closed or detect) for the prompt-injection and evidence-boundary behaviour of the existing Applied AI Security Triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run executable probes against the real investigation code on hostile inputs. 4) Write a bounded policy memo whose citations, tables and numbers are machine-checked against the register and a computed three-policy abstention comparison on the 24 held-out synthetic cases. 5) Keep abstention described as an evidence contract and an analogy, not a refusal policy. 6) Add no new model-quality claims. The builder reports that existing code, tests and results were not changed; no diff against the original files was available to confirm this.

## Solution and technologies

portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register (checks that cited symbols, test methods and result files exist, codes resolve, nothing is unused, mitigation kinds are known, residual-risk text is present and the root is not empty) and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing). The probes call the existing prepare_observation, investigate and planner code on crafted inputs. A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. A CLI offers check and render. portfolio/policy_memo.py provides abstention_profile and score, which compare evidence-contract abstention, an ignore-preconditions variant and always-abstain on the 24 held-out synthetic cases, counting correct, unsupported-answer, over-abstention and wrong decisions. Its check_memo verifies required sections, cited paths and symbols (fenced blocks ignored), threat and control tables against the register, scope-limit statements and the numeric table. docs/POLICY_MEMO.md is the memo and docs/application-d3322158.md the research note. Tests are in tests_security/test_threat_model.py (RegisterTests, ProbeTests, CommandAndNoteTests) and tests_security/test_policy_memo.py (ProfileTests, MemoConsistencyTests, CommandTests). Technologies: Python standard library and unittest, on top of the repository's own triage, data and identity modules. SQLite belongs to the inherited pipeline and is not exercised by the new code.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Latest validation (host with CPU PyTorch 2.15.0+cpu installed): the focused run of the two new test modules (18 threat-model plus 22 policy-memo tests, 40 in total) passed in 0.284 s. The wheel build exited 0. `python -m portfolio.policy_memo check` exited 0 with empty memo_problems and register_problems and scope triage_abstention_analogy_only. These are consistency and regression checks on synthetic data; they do not show that the threat analysis is correct or complete.

Abstention-policy comparison, a deterministic rule-planner computation (no model, no seeds) on the 24 held-out synthetic cases, 9 of which expect abstention. Columns: correct / unsupported answers / over-abstentions / wrong. Evidence-contract abstention 24/0/0/0. Ignoring unmet preconditions 21/3/0/0; the three unsupported answers are the incomplete-collection cases. Always abstaining 9/0/15/0. The ignore-preconditions variant bypasses several controls at once (planner, plan validation, snapshot isolation, blocked_reason), so its row does not isolate any single mitigation. The checker confirms that the memo table equals this computed profile.

Inherited measurement, not re-run in this extension (results/security_triage_v2/REPORT.md): a reference linear policy (not an LLM; rank-2 update of a seeded linear classifier), single seed, synthetic templates shared across splits (32 train, 16 validation, 24 held-out). On the 24 held-out cases the adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 plans rejected by the executor. This says nothing about pretrained or LoRA language models or general prompt-injection resistance.

A 164-test combined-command run (126.676 s) is quoted in earlier documentation. It was not repeated in the latest validation and no supplied artifact backs it, so it is not counted here. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

## Scope and limitations

The probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) with templates shared across splits. They are not a prompt-injection benchmark and give no evidence of general robustness.

Abstention is an evidence contract, not a refusal policy. The comparison is a deterministic rule-planner computation and measures nothing about language models.

The threat model covers prompt injection and evidence-boundary failures of this triage workflow only. It does not model harm from cyber-capable models and has no taxonomy of dangerous capabilities.

T6 (model-input drift) has no probe. The hostile_note and evidence_aliasing probes have no control-removal test.

The inherited 24/24 result comes from a single-seed reference linear policy on synthetic data and only ties the rule baseline. It says nothing about pretrained or LoRA models, and the full pretrained-security experiment remains unrun.

The memo is an unpublished writing sample with no external review. It uses conceptual analysis, not interviews or formal qualitative coding. Its literature section is a static pointer, not ongoing tracking. The checker verifies consistency between memo and code, not that the analysis is correct.

Collection completeness is a caller assertion. Hashes and replay are integrity checks, not signatures or authentication of historical inference.

The validated environment had CPU PyTorch 2.15.0+cpu installed and reused system packages. Running the new modules without PyTorch or Transformers, and a clean-machine installation, are not verified. No GPU, edge, power or Windows measurements exist.

No diff against the original Markdown was available, so the statement that existing code, tests and results are unchanged rests on the builder's report. The 164-, 142- and 124-test combined-command figures in older documents are quoted, unrepeated and not backed by the latest artifacts.

Generated *.verified-*.md snapshot files keep earlier wording, such as 142-test or timing figures. docs/application-d3322158.md still contains an earlier requirement-coverage table with superseded labels. Stray tmp* test-run directories in the project root should be excluded from publication. The texts of DOCUMENTATION.md, HISTORY.md, docs/application-d3322158.md and docs/POLICY_MEMO.md were not supplied, so they could not be checked for the old '164 tests in 126.676 s' wording; they should be searched for '164', '126.676', '142' and '124-test'.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
