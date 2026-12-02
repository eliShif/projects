# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

LLM-assisted security triage reads untrusted text such as alert notes and event strings and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, how well each control is evidenced, and whether the documented controls still exist in the code. Policy documents for such a workflow can drift away from the code they describe.

## What it does

Applied AI Security Triage extension: an executable threat register with five deterministic probes, a computed abstention-policy memo, an ordered allow/refuse/abstain policy for structured agent requests, and an evidence-graded mitigation taxonomy (implemented, tested_in_software, measured). Checkers fail when documents, JSON and code drift apart. The latest validation passed 94 unittest cases and a wheel build, and the taxonomy check reported no problems (8 tested_in_software, 2 measured). All data is synthetic, and there is no language-model measurement.

1) Record a closed register of six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect) for the prompt-injection and evidence-boundary behaviour of the existing Applied AI Security Triage workflow. 2) Run executable probes against the real investigation code. 3) Compare abstention policies and define an ordered allow/refuse/abstain policy for structured agent requests. 4) Grade each mitigation as implemented, tested_in_software or measured, and fail automatically when a document, the JSON data and the code disagree. 5) Add these capabilities without changing existing modules, tests or earlier results, and without adding new performance claims.

## Solution and technologies

Four additive standard-library Python modules sit on top of the existing triage, dataset and identity code.
- portfolio/threat_model.py: closed registers (THREATS, FAILURE_MODES, MITIGATIONS, SCOPE_LIMITS), validate_register, and five deterministic probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call the real prepare_observation/investigate/planner code. A crashing probe counts as a failure. CLI: `python -m portfolio.threat_model check|render`.
- portfolio/policy_memo.py: abstention_profile compares three abstention policies on the 24 held-out synthetic cases. check_memo verifies that docs/POLICY_MEMO.md cites existing paths and symbols and that its tables and numbers match the register and the computed profile.
- portfolio/request_policy.py: ordered rules P1-P8 return allow, refuse or abstain from request fields and the prepared observation. The free-text alert note is never read. Non-allowed requests are also forced through the unchanged executor. request_profile scores four policies (rule policy, schema-only, allow-all, refuse-all) over 192 synthetic request variants. check_proposal ties docs/policy/REFUSAL_POLICY_PROPOSAL.md to the code.
- portfolio/mitigation_taxonomy.py plus docs/policy/mitigation_taxonomy.json: check_taxonomy resolves implementation symbols, tests and result-file excerpts. Cited paths are confined to the repository root, so absolute paths, '..' segments and escaping symlinks are rejected. It rejects numbers attached to unmeasured controls, and it checks that the Markdown table matches the JSON and the register.
Written documents are under docs/ and docs/policy/ (policy memo, refusal-policy proposal, taxonomy, recommendations).

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Latest verified host results (CPU virtual environment with system site packages; the worker run exited 0 for all three commands):
- Focused unittest run (preservation test plus the four extension test modules): 94 tests, OK, 0.767 s.
- Wheel build succeeded (applied_ai_security_triage-0.1.0-py3-none-any.whl).
- `python -m portfolio.mitigation_taxonomy check` reported no problems and grade counts of 8 tested_in_software, 2 measured and 0 implemented (10 graded controls).

Executed deterministic rule comparison (no seeds, no language model): three abstention policies on the 24 held-out synthetic cases, 9 of which expect abstention. Columns are cases / correct / unsupported answers / over-abstentions / wrong.
- Evidence-contract abstention: 24 / 24 / 0 / 0 / 0.
- Ignoring unmet preconditions: 24 / 21 / 3 / 0 / 0. The three unsupported answers are the incomplete-collection cases.
- Always abstaining: 24 / 9 / 0 / 15 / 0.
The labels follow from the same rule design, so this shows conformance and trade-off structure, not correctness of the rules.

Retained earlier measurement (not re-measured here), cited by the two 'measured' mitigations M3 and M4: results/security_triage_v2/REPORT.md. Method: a seeded linear reference classifier with a rank-2 update (not an LLM), single seed, synthetic data with event templates shared across splits (32 train, 16 validation, 24 held-out; validation-selected step 96 of 96). Held-out results: the adapted arm and the rule-baseline arm each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule baseline. The untrained base arm reached 6/24 with 18 plans rejected by the executor. This does not show prompt-injection resistance for unseen attacks or any pretrained/LoRA model behaviour.

The 192-variant request-policy comparison is implemented and its table is checked against the code by tests. Its per-policy counts are not reproduced in this card.

## Scope and limitations

Scope is prompt-injection and evidence-boundary threats of one synthetic triage workflow. It is not a model of harm from cyber-capable models and not a taxonomy of dangerous AI capabilities.

The request policy covers structured requests to one agent. It is not a refusal policy for natural-language model prompts, and there is no harmful-prompt corpus, reviewer agreement or language-model measurement. Comparison labels follow from the same rule design.

Probes are deterministic fixtures on synthetic data, not a prompt-injection benchmark. hostile_note and evidence_aliasing have no control-removal test, and T6 (model-input drift) has no probe.

Only M3 and M4 are graded 'measured'. They rest on a single-seed linear-policy table with shared templates that was not re-measured and does not show resistance to unseen attacks.

The memo, proposal and recommendations are unpublished and externally unreviewed. They use conceptual analysis without interviews or coding, and the literature mapping is a static pointer. No ongoing policy tracking or professional analyst experience is evidenced. Checkers confirm document-code consistency, not that the analysis is correct.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference or provenance. The completeness flag that drives abstention is caller-asserted.

Verification was done on a CPU host with a system-site-packages virtual environment. A clean-machine installation, GPU, edge, power and Windows measurements are not established. The extension modules import only the standard library (read from source, not confirmed by a separate run).

The long combined regression suite (scripts/test_model_identity.py) and a full pretrained-security research experiment were not run in this validation. Tiny random-model tests show integration only.

The wheel build uses --no-index and --no-build-isolation, so it needs setuptools already present.

Leftover tmp* scratch directories from interrupted earlier suites are hidden by nested .gitignore files rather than deleted, and generated *.verified-* snapshot files remain as historical copies. Both should be excluded from any published tree; root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
