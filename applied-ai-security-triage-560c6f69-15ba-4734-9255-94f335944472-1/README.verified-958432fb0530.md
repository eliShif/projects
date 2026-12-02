# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (injected instructions, scope leakage, unsupported "no finding" claims, plan escape, evidence aliasing, model-input drift), which controls address them, whether those controls still exist in the code, and how refusal differs from abstention when the evidence contract is unmet. This extension adds an auditable, machine-checked layer for one synthetic, read-only triage workflow.

## What it does

Applied AI Security Triage extension: an executable threat model (T1-T6, F1-F8, M1-M9) with five deterministic probes, an ordered allow/refuse/abstain request policy, a three-policy abstention comparison and an evidence-graded mitigation taxonomy for a synthetic read-only LLM triage workflow. Checkers tie every document, JSON entry and cited symbol to the code. The latest worker validation passed 87 focused tests, built the wheel and ran the taxonomy check (2 measured and 8 tested_in_software controls) with exit 0. The scope is defensive and synthetic, and the retained single-seed reference-policy result was not re-measured.

1) Record threats T1-T6, failure modes F1-F8 and typed mitigations M1-M9 (prevent, fail_closed, detect) tied to real symbols, tests and result files. 2) Run deterministic probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases. 4) Define an ordered allow/refuse/abstain policy (P1-P8) for structured agent requests. 5) Grade each mitigation as implemented, tested_in_software or measured, and fail on drift between documents, JSON and code. 6) Keep the scope honest: defensive, synthetic, not a model of cyber-capable-model harm and not a refusal policy for natural-language prompts.

## Solution and technologies

Four additive Python modules and four unittest modules sit on top of the existing triage code. portfolio/threat_model.py holds the closed registers and validate_register; five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call prepare_observation/investigate, and a crashing probe counts as failed. portfolio/policy_memo.py computes the three-policy abstention comparison and checks docs/POLICY_MEMO.md against the code. portfolio/request_policy.py implements ordered rules P1-P8 (refuse = outside the agent's authority, abstain = evidence contract unmet, alert note never read) and scores four policies over 192 request variants (8 per held-out case). portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json, which grades each control and requires a verbatim result-file excerpt for the measured grade and rejects numbers on unmeasured controls. Each module has a check CLI that prints a JSON report and ok/failed. Written documents (policy memo, refusal-policy proposal, taxonomy table, recommendations) are verified against the code by the same checkers.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Verified on the host after the latest worker run: the focused four-module test run (threat model, policy memo, request policy, mitigation taxonomy) passed 87 tests in 1.077 s, exit 0; the wheel build succeeded (applied_ai_security_triage-0.1.0, exit 0); and `python -m portfolio.mitigation_taxonomy check` exited 0 with grade counts implemented 0, tested_in_software 8, measured 2 and no taxonomy problems. Descriptive, deterministic comparisons computed by the code on synthetic held-out cases (24 cases, 9 expecting abstention): evidence-contract abstention 24 correct, 0 unsupported, 0 over-abstentions; ignoring unmet preconditions 21 correct with 3 unsupported answers (the incomplete-collection cases); always abstaining 9 correct with 15 over-abstentions. The request-policy comparison covers 192 request variants and shows conformance of the code to its own rule table, not that the rules are right. Only two controls (M3, M4) carry a measured grade; they rest on one retained, not re-measured result: a seeded reference linear policy (rank-2 update, not an LLM), single seed, synthetic data with templates shared across splits (32 train / 16 validation / 24 held-out). On the 24 held-out cases the adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control; the untrained base reached 6/24 with 18 rejected plans. This does not show resistance to unseen attacks or describe pretrained or LoRA model behaviour. Other inherited experiments keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

## Scope and limitations

Defensive and synthetic scope: the threat model covers prompt-injection and evidence-boundary failures of one read-only triage workflow, not harm from cyber-capable models, and the taxonomy is of mitigations, not of dangerous AI capabilities.

The request policy covers structured agent requests only; there is no harmful-prompt corpus, reviewer agreement or language-model measurement, and its comparison labels follow from the same rule design (conformance, not correctness).

Probes are deterministic fixtures, not a prompt-injection benchmark. hostile_note and evidence_aliasing have no control-removal test, and T6 (model-input drift) has no probe.

Only M3 and M4 are graded measured, resting on one retained single-seed reference-linear-policy result on synthetic data with shared templates that was not re-measured; the adapted arm only tied the rule baseline.

Hashes and artifact replay detect inconsistency but do not authenticate inference or provenance; the completeness flag that drives abstention is caller-asserted.

Documents are unpublished writing samples without external review; the literature mapping is one static pointer, and no ongoing policy tracking is evidenced.

Only `portfolio.mitigation_taxonomy check` has a standalone recorded run; the other check commands are covered by unit tests only.

A clean-machine install is not established (system site-packages reused); a full pretrained-security experiment remains unrun; no GPU, edge, power or Windows measurements exist.

Generated *.verified-* snapshot files remain in the workspace as traceability copies; the root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative, and some older snapshot families were not audited line by line.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
