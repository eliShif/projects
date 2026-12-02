# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit, checkable record of what can go wrong, which controls address it, and what evidence supports each control, claims about the workflow's safety can drift away from the code. The same applies to decisions about when an agent should act, refuse or abstain on a structured request.

## What it does

Additive extension of Applied AI Security Triage that adds an executable threat and failure-mode register with five probes, an abstention-policy comparison memo, an ordered allow/refuse/abstain policy for structured agent requests, and an evidence-graded mitigation taxonomy. Checkers fail on unresolved references or document/code drift. The latest worker validation passed the 87-test focused run, the wheel build and the taxonomy check. The scope is one synthetic workflow, with no language-model measurement.

Extend the existing Applied AI Security Triage project, additively and without editing existing modules, with four checkable components. (1) A threat and failure-mode register with executable probes. (2) A computed comparison of abstention policies, with a written memo checked against the code. (3) An ordered allow/refuse/abstain decision policy for structured agent requests. (4) A mitigation taxonomy graded by evidence (implemented, tested_in_software, measured). Checkers should fail when documents, JSON and code disagree. The scope is deliberately limited to prompt-injection and evidence-boundary behaviour of one synthetic workflow.

## Solution and technologies

Four standard-library Python modules sit on top of the existing triage, dataset and identity code.
- portfolio/threat_model.py holds the closed registers: failure modes F1-F8, mitigations M1-M9 typed prevent, fail_closed or detect, and threats T1-T6 with residual-risk text. validate_register resolves every cited symbol, test and result file. Five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) run the real investigation code. A crashing probe counts as a failure.
- portfolio/policy_memo.py computes three abstention policies on the 24 held-out synthetic cases and checks that docs/POLICY_MEMO.md agrees with the register and the computed numbers.
- portfolio/request_policy.py applies eight ordered rules (P1-P8) that return allow, refuse or abstain. The alert note is never read. Non-allowed requests are also forced through the unchanged executor to confirm they produce no citations or actions. request_profile scores four policies over 192 synthetic request variants.
- portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json and MITIGATION_TAXONOMY.md against the register. It requires a verbatim excerpt from a retained result file for the measured grade and rejects numbers on unmeasured controls.
Each module has a check CLI that prints a JSON report and then ok or failed. Written documents are in docs/policy/ and docs/.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Software-verified behaviour of this extension:
- Probes: all five pass on the current code. Control-removal tests make three of them fail when their control is patched out (plan_escape, scope_leakage, unsupported_negative). hostile_note and evidence_aliasing have no control-removal test, and T6 (model-input drift) has no probe.
- Abstention-policy comparison (computed, descriptive; deterministic rule planner on the 24 held-out synthetic cases, 9 of which expect abstention; cases / correct / unsupported answers / over-abstentions / wrong). Evidence-contract abstention scores 24/24/0/0/0. Ignoring unmet preconditions scores 24/21/3/0/0, where the three unsupported answers are the incomplete-collection cases. Always abstaining scores 24/9/0/15/0. These are counts for decision rules, not a seeded experiment, and the checker confirms the memo table equals the computed profile.
- Request policy: eight ordered rules, with a four-policy comparison over 192 synthetic request variants. Tests check that removing the evidence precondition or the scope rule changes the counts. The labels follow from the same rule design, so this shows conformance to the table, not that the rules are right.
- Taxonomy: `python -m portfolio.mitigation_taxonomy check` reported 10 graded controls (8 tested_in_software, 2 measured, 0 implemented) and no problems.
- Inherited measurement, not re-measured here: the two measured grades (M3, M4) rest on results/security_triage_v2/REPORT.md. That is a single-seed reference linear policy (rank-2 update of a seeded linear classifier, not an LLM) on synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 failed plans. This does not show resistance to unseen attacks or any language-model behaviour.
Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarised in this card.

## Scope and limitations

The threat model covers prompt-injection and integrity threats to one synthetic triage workflow. It does not model harm from a cyber-capable model.

The taxonomy covers mitigations of one workflow. It is not a taxonomy of dangerous AI capabilities.

The request policy covers structured requests to one agent, not natural-language model prompts. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

Only two controls (M3, M4) are graded measured. They rest on the retained single-seed reference-linear-policy table in results/security_triage_v2/REPORT.md, which was not re-measured. That table uses synthetic data with shared templates and does not show resistance to unseen attacks.

Two probes (hostile_note, evidence_aliasing) have no control-removal test, and T6 has no probe.

The checkers verify consistency between documents, code and computed numbers. They do not verify that the analysis is correct.

The memo, proposal and recommendations are unpublished, not externally reviewed and based on conceptual analysis rather than interviews or coding. There is no ongoing policy-news tracking, publication or professional analyst experience.

Hashes and artifact replay detect inconsistency. They are not signatures or locks and do not authenticate historical inference. The completeness flag that drives abstention is caller-asserted.

The check CLIs of threat_model, policy_memo and request_policy have no standalone run, only unit tests that call main. The combined 211-test command was not re-run in this validation.

The new modules are believed to use only the standard library, based on reading the source. The environment reused system packages and CPU PyTorch, and a clean-machine installation was not established. No GPU, edge, power or Windows measurements exist, and a full pretrained-security experiment remains unrun.

The wheel build uses --no-index and --no-build-isolation, so it needs setuptools already present in the environment.

Generated *.verified-* snapshot files remain in the repository as traceability records of earlier states and can contain superseded test counts or timings. README.md and CODE_MAP.md in the repository root are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
