# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, and whether the claimed controls still exist in the code. Safety-relevant decision rules (when to allow, refuse or abstain) are also often written as prose that drifts away from the implementation. This extension of the Applied AI Security Triage project addresses that gap for one synthetic, read-only triage workflow.

## What it does

Applied AI Security Triage extension: an executable threat register with probes, an evidence-graded mitigation taxonomy, a computed abstention-policy memo and an ordered allow/refuse/abstain policy for structured agent requests. Python/unittest checkers fail when documents, JSON and code disagree. All data are synthetic. The host run passed 94 focused tests, the wheel build and the taxonomy check. No language model was measured.

1) Record a closed register of six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files. 2) Run executable probes against the real investigation code rather than mock logic. 3) Compare three abstention policies computationally and document the comparison in a policy memo whose numbers are checked against the code. 4) Specify an ordered allow/refuse/abstain decision policy (rules P1-P8) for structured agent requests, bounded to this workflow. 5) Grade every mitigation by evidence level (implemented, tested_in_software, measured) and fail when documents, JSON and code disagree. 6) State scope limits explicitly: abstention is an evidence contract, not a refusal policy for model prompts, and the work does not model harm from cyber-capable models.

## Solution and technologies

Four additive Python modules, each with a unittest module and a checker CLI, built on the existing triage, dataset and identity code without modifying it.

- portfolio/threat_model.py: closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS) and validate_register, which rejects missing symbols, tests or result files, unknown or unused codes, and empty residual-risk text. Five deterministic probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call prepare_observation, investigate and the planners on crafted inputs; a crashing probe counts as a failure and plan_escape has a valid-plan positive control. CLI: `python -m portfolio.threat_model check|render`.
- portfolio/policy_memo.py: abstention_profile scores three policies (evidence-contract, ignore-preconditions, always-abstain) on the 24 held-out synthetic cases; check_memo verifies sections, cited paths and symbols, threat/control tables and numeric rows of docs/POLICY_MEMO.md against the computed profile. CLI: check|profile.
- portfolio/request_policy.py: decide() applies ordered rules P1-P8 to a structured request (operation, alert ID, optional caller disposition) and never reads the free-text alert note; requests are also pushed through the unchanged executor as defence in depth. request_profile compares four policies on 192 request variants (8 per held-out case), with separate counts for harmful-allowed, unsupported-allowed, over-refused, over-abstained and misrouted decisions. check_proposal verifies docs/policy/REFUSAL_POLICY_PROPOSAL.md against the code.
- portfolio/mitigation_taxonomy.py and docs/policy/mitigation_taxonomy.json: grades M1-M10 as implemented, tested_in_software or measured. check_taxonomy resolves implementation and test symbols, requires a verbatim result-file excerpt for the measured grade, rejects numbers on unmeasured controls, confines referenced paths to the repository root (_confined) and detects drift from the register and the Markdown table.

Control-removal tests patch out the plan validator, strict JSON parser, scoped retrieval and abstention logic for three of the five probes (plan_escape, scope_leakage, unsupported_negative); hostile_note and evidence_aliasing have no such test and T6 (model-input drift) has no probe, relying on the existing identity tests (M8 hashes, M9 artifact replay).

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Verified on the host (CPU, Python venv with --system-site-packages): the five-module focused unittest command ran 94 tests in 0.775 s, OK; the wheel build succeeded (applied_ai_security_triage-0.1.0); `python -m portfolio.mitigation_taxonomy check` exited 0 and printed no taxonomy problems, with grade counts of 2 measured, 8 tested_in_software and 0 implemented across the 10 graded controls (M1-M10). The check commands of threat_model, policy_memo and request_policy had no standalone run; they are covered only by unit tests that call main.

Computed, descriptive comparison of three abstention policies on the 24 synthetic held-out cases (9 expect abstention), deterministic rule planner, no seed or model; columns are cases / correct / unsupported answers / over-abstentions / wrong: evidence-contract abstention 24/24/0/0/0; ignoring unmet preconditions 24/21/3/0/0 (the 3 are the incomplete-collection cases); always abstaining 24/9/0/15/0. These counts follow from the decision rules and are not a generalization claim.

The four-policy request comparison covers 192 synthetic request variants (8 per held-out case). Its expected labels follow from the same rule design, so it shows that the code conforms to the written table, not that the rules are correct; its per-policy counts are computed by `python -m portfolio.request_policy profile` and checked against the proposal, and are not reproduced here because no observed output was supplied.

Inherited measurement, not re-measured here (results/security_triage_v2/REPORT.md): a seeded reference linear policy (not an LLM; rank-2 update), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases, 9 expecting abstention). Adapted arm and rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control; the untrained base reached 6/24 with 18 rejected plans. These are the basis of the two measured grades (M3, M4) and say nothing about pretrained or LoRA models or unseen attacks. Other inherited experiments keep their own reports, linked from HISTORY.md, and are not summarized in this card.

## Scope and limitations

Probes, policy comparisons and request variants use small synthetic data with shared templates and deterministic rules. They are not a prompt-injection benchmark, measure no language model, and show conformance to the rule design rather than correctness or generalization.

The threat model covers prompt-injection and evidence-boundary failures of one synthetic triage workflow. It does not model harm from cyber-capable models and is not a taxonomy of dangerous AI capabilities.

Only three of five probes (plan_escape, scope_leakage, unsupported_negative) have control-removal tests; hostile_note and evidence_aliasing do not, and T6 (model-input drift) has no probe.

The request policy decides allow/refuse/abstain for structured agent requests only. It is not a refusal policy for natural-language prompts; no harmful-prompt corpus, reviewer agreement or language-model measurement exists.

Only M3 and M4 are graded measured. They rest on a retained single-seed reference-linear-policy table (not an LLM) that only tied the rule baseline and was not re-measured; it does not indicate resistance to unseen attacks or pretrained/LoRA behaviour.

Only `portfolio.mitigation_taxonomy check` has a standalone recorded run; the check commands of threat_model, policy_memo and request_policy are covered only by unit tests that call main.

The combined suite scripts/test_model_identity.py was not re-run; its 216-test baseline is a recorded figure from project documents.

Hashes and artifact replay detect inconsistency but do not authenticate historical inference or provenance. The completeness flag that drives abstention is caller-asserted.

threat_model.validate_register resolves cited paths without confining them to the repository, unlike mitigation_taxonomy (_confined); left unchanged.

A full pretrained-security research experiment remains unrun; tiny random-model tests elsewhere in the repository establish integration only.

The documents are unpublished and externally unreviewed; the literature mapping is one static pointer. No publication, professional cyber or policy-analyst experience, or ongoing policy tracking is evidenced.

The environment reused system packages through --system-site-packages with CPU PyTorch; a clean-machine installation and any GPU, edge, power or Windows measurements are not established, and the wheel build needs setuptools already installed.

Retained *.verified-* snapshots are historical copies that may quote older counts (211, 87, 92, 124, 142, 164) and carry superseded notices; the root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative, and snapshots and tmp* scratch directories should be excluded from any published tree.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
