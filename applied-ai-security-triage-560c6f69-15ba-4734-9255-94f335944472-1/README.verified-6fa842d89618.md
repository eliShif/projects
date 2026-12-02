# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, and whether the claimed controls still exist in the code. Policy arguments about when a system should abstain are also hard to check against the implementation they describe.

## What it does

Executable threat model and policy memo for an evidence-bounded LLM security-triage workflow, in Python. A closed register of 6 threats, 8 failure modes and 9 typed mitigations (prevent, fail_closed, detect) is validated against the code, and five deterministic probes run the real investigation code on hostile inputs (three have control-removal tests). A policy memo is machine-checked against the register and a computed comparison of three abstention policies on 24 synthetic held-out cases (24, 21 and 9 correct), framed as an analogy to refusal trade-offs and not a refusal policy or a language-model measurement. Latest validation: 40 focused tests, the wheel build and the memo check all passed. Scope is prompt-injection and evidence-boundary failures only. The 164-test combined run quoted in older documents is unverified.

1) Record a closed, executable register of 6 threats, 8 failure modes and 9 typed mitigations (prevent, fail_closed, detect) for the prompt-injection and evidence-boundary behaviour of an evidence-bounded triage workflow, with every entry tied to existing symbols, tests and result files. 2) Run deterministic probes against the real investigation code. 3) Write a policy memo whose file, symbol, table and number claims are machine-checked against the register and a computed comparison of three abstention policies. 4) State scope plainly: abstention here is an evidence contract and not a refusal policy, and harm from cyber-capable models is not modelled. 5) Add no new model-quality claims.

## Solution and technologies

portfolio/threat_model.py holds the registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register (rejects missing, unknown, unused or empty references, unresolved codes and an empty root) and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call prepare_observation, investigate and the planners on crafted inputs. A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. The CLI offers check and render. portfolio/policy_memo.py implements abstention_profile and score (counting correct, unsupported-answer, over-abstention and wrong decisions for evidence-contract abstention, an ignore-preconditions variant and always-abstain over the 24 held-out synthetic cases) and check_memo, which verifies required sections, cited paths and symbols, register-consistent threat and control tables and the numeric policy rows of docs/POLICY_MEMO.md. A research note (docs/application-d3322158.md) covers scope, taxonomy and limits. The new modules use the Python standard library plus the repository's own triage, data and identity modules.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Latest validation: the focused run of the two new test modules passed, the wheel build succeeded, and `python -m portfolio.policy_memo check` exited 0 with empty memo_problems and register_problems and scope "triage_abstention_analogy_only". Register: 6 threats, 8 failure modes, 9 mitigations; 5 probes, of which 3 (plan_escape, scope_leakage, unsupported_negative) have control-removal tests; hostile_note and evidence_aliasing have none, and T6 (model-input drift) has no probe and relies on the existing identity tests.

Abstention-policy comparison (24 held-out synthetic cases, 9 expecting abstention; deterministic rule planner, shared templates; cases / correct / unsupported answers / over-abstentions / wrong): evidence-contract abstention 24/24/0/0/0; ignoring unmet preconditions 24/21/3/0/0 (the three unsupported answers are the incomplete-collection cases); always abstaining 24/9/0/15/0. The ignore-preconditions variant also skips the planner, plan validation and snapshot isolation, so the table does not isolate a single control. It measures no language model and nothing about refusal of dangerous prompts.

Inherited, not re-measured here: in results/security_triage_v2/REPORT.md a seeded linear reference policy (not an LLM; rank-2 update; single seed; 32 train / 16 validation / 24 held-out synthetic cases with templates shared across splits) reached 24/24 grounded-correct and 9/9 correct abstentions, the same as the rule baseline (so adaptation only tied it), while the untrained base reached 6/24 with 18 rejected plans. This says nothing about pretrained or LoRA language models. Other repository experiments keep their own reports and negative findings in HISTORY.md and are not summarised in this card.

A 164-test combined run of scripts/test_model_identity.py (243.168 s) is quoted from earlier documentation; no supplied artifact backs it, so it is not a verified result and is excluded from these results.

## Scope and limitations

Probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) with shared templates; they are not a prompt-injection benchmark and give no evidence of general robustness or isolation of arbitrary Python plugins.

Abstention is an evidence contract, not a refusal policy. The comparison measures no language model, and the ignore_preconditions variant bypasses several controls, so it does not isolate one mitigation.

The threat model covers prompt-injection and evidence-boundary failures of this workflow only: no harm model for cyber-capable models and no taxonomy of dangerous AI capabilities.

T6 (model-input drift) has no probe; hostile_note and evidence_aliasing have no control-removal test.

check_memo verifies consistency between memo and repository, not that the analysis is correct. The memo and research note are unpublished project-scope writing samples with no external review, no interviews or coding methodology, and a static literature pointer used as motivation only.

The 164-test / 243.168 s combined run is quoted from earlier documentation with no supporting artifact and is not verified; some generated *.verified-*.md snapshots still carry earlier wording (126.676 s, 142-test figures).

The inherited 24/24 versus 6/24 result is a single-seed seeded linear reference policy that ties the rule baseline; the full pretrained-security experiment remains unrun and tiny random-model tests show integration only.

Collection completeness is a caller assertion; hashes are integrity checks, not signatures or locks.

Installation reused an existing CPU environment with system packages; no clean-machine installation, GPU, edge, power or Windows measurement exists, and running without PyTorch/Transformers was not verified.

SQLite is used by the wider pipeline, not by the new modules or tests.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
