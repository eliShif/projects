# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, how abstention differs from refusal, and which mitigation claims are only implemented, which are tested in software, and which are actually measured.

## What it does

Additive extension of the Applied AI Security Triage project that adds an executable threat model (6 threats, 8 failure modes, 9 typed mitigations, five probes), a computed abstention-policy memo, an ordered allow/refuse/abstain policy for structured agent requests, and an evidence-graded mitigation taxonomy (implemented, tested_in_software, measured). Checkers fail on drift between documents, JSON and code. The software checks pass: a focused 87-test run, the wheel build and the taxonomy check. All data are synthetic, no language model is measured, and the only measured controls rest on a retained single-seed reference-policy result.

1) Record a scoped register of 6 threats, 8 failure modes and 9 typed mitigations (prevent, fail_closed, detect) for the prompt-injection and evidence-boundary behaviour of the existing synthetic triage workflow, each tied to real code symbols, tests and result files. 2) Run executable probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases and document it in a checked policy memo. 4) Propose an ordered allow/refuse/abstain policy for structured agent requests, with checked written proposal. 5) Grade each mitigation as implemented, tested_in_software or measured, and reject unsupported grades. 6) Add modules, tests and documents only; leave existing code, tests and results unchanged and keep earlier experiments' reports and negative findings in their own reports.

## Solution and technologies

Four standard-library Python modules sit beside the existing triage, data and register code and import it without changing it. `portfolio/threat_model.py` holds the closed registers (FAILURE_MODES F1-F8, MITIGATIONS M1-M9, THREATS T1-T6, SCOPE_LIMITS), `validate_register` and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call the real `prepare_observation`/`investigate` code. `portfolio/policy_memo.py` computes a three-policy abstention comparison on the 24 held-out synthetic cases and `check_memo` verifies that docs/POLICY_MEMO.md agrees with the code and register. `portfolio/request_policy.py` implements ordered rules P1-P8 that return allow, refuse or abstain for structured requests (the free-text alert note is never read), a defence-in-depth path through the unchanged executor, eight request variants per held-out case (192 requests), a four-policy error-class profile and a proposal checker. `portfolio/mitigation_taxonomy.py` plus docs/policy/mitigation_taxonomy.json grade each control (M1-M9 and the request policy M10) and `check_taxonomy` resolves symbols and tests, requires a verbatim excerpt from a retained result file for the measured grade, rejects numbers on unmeasured controls and detects drift between JSON, Markdown and register. Each module has a `check` command line entry point printing a JSON report and ok/failed.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Software checks (verified by the worker): a focused run of the four new test modules passed 87 tests with exit 0; the wheel build succeeded; and `python -m portfolio.mitigation_taxonomy check` exited 0, reporting 10 graded controls (8 tested_in_software, 2 measured, 0 implemented) and no taxonomy problems. These show that the code, documents and register are internally consistent. They do not show model quality.

Computed descriptive comparison (deterministic rules, 24 held-out synthetic cases, 9 of which expect abstention; no language model): evidence-contract abstention 24/24 correct with 0 unsupported answers and 0 over-abstentions; ignoring unmet preconditions 21/24 correct with 3 unsupported answers (the incomplete-collection cases); always abstaining 9/24 correct with 15 over-abstentions. The checker confirms the memo's table equals this computed profile. The request-policy profile covers 4 policies over 192 synthetic request variants (8 per held-out case); its labels follow from the same rule design, so it shows conformance to the table and not that the rules are right.

Inherited, not re-measured here: the two measured controls (M3, M4) rest on the retained single-seed reference-linear-policy result in results/security_triage_v2/REPORT.md (rank-2 update of a seeded linear classifier, not an LLM; synthetic data with templates shared across splits; 32 train, 16 validation, 24 held-out cases). On that table the base arm reached 6/24 grounded-correct with 18 rejected plans, while the adapted arm and the rule baseline each reached 24/24 and 9/9 correct abstentions, so adaptation only tied the rule control. This does not show resistance to unseen attacks or any pretrained or LoRA model behaviour.

Combined command: the saved baseline output of `scripts/test_model_identity.py` for the four-extension state reports 211 tests and OK. It was not re-run in this validation and no timing is quoted. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md.

## Scope and limitations

The threat model covers prompt-injection and evidence-boundary failures of this synthetic triage workflow only; it does not model harm from cyber-capable models, and T6 (model-input drift) has no probe and relies on existing identity tests.

The taxonomy grades mitigations of one workflow; it is not a taxonomy of dangerous AI capabilities.

The request policy decides allow, refuse or abstain for structured agent requests only. It is not a refusal policy for natural-language prompts, and no harmful-prompt corpus, reviewer agreement or language-model measurement exists. The four-policy comparison labels follow from the same rule design.

Only M3 and M4 are graded measured, resting on a retained single-seed reference-linear-policy table on synthetic data with shared templates that was not re-measured here; it is not an LLM result and the adapted arm only tied the rule baseline.

Probes and comparisons are deterministic checks on small synthetic data, not a prompt-injection benchmark; they show no general prompt-injection resistance or isolation of arbitrary Python plugins. hostile_note and evidence_aliasing lack control-removal tests.

Collection completeness is a caller-asserted flag. Hashes and artifact replay detect inconsistency; they do not authenticate historical inference and are not signatures or locks.

Documents are unpublished, unreviewed and based on conceptual analysis without interviews or coding; the literature mapping is a static pointer. No publication, ongoing policy tracking or professional analyst experience is evidenced.

Of the extension's check commands, only mitigation_taxonomy check was run standalone; threat_model, policy_memo and request_policy checks are covered only by unit tests calling main. The 211-test combined-command baseline was not re-run here and no timing is quoted.

The environment reused system packages through a system-site-packages virtual environment with CPU PyTorch 2.15.0+cpu; a clean-machine install is not established. The extension modules are believed to need only the standard library, but this was read from source and not confirmed by a clean run. The wheel build needs setuptools already installed (--no-index, --no-build-isolation). No GPU, edge, power or Windows measurements exist, and the full pretrained-security experiment remains unrun.

Generated *.verified-* snapshot files are historical copies of earlier document states and some contain malformed tables; the root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
