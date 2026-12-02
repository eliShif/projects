# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text such as alert notes and event strings and produces findings. Without an explicit, checkable threat model it is unclear which failures can occur (injected instructions, scope leakage, plan escape, unsupported "no finding" claims, evidence mutation, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, and how a refuse-versus-abstain decision should be separated from an evidence contract. This component adds a scoped, executable policy and mitigation layer to the existing Applied AI Security Triage workflow. It is not a model of harm from cyber-capable models.

## What it does

Executable threat model, evidence-graded mitigation taxonomy and allow/refuse/abstain request policy for a synthetic, evidence-bounded LLM security-triage agent. It has 6 threats, 8 failure modes and 9 mitigations, with probes that run the real investigation code. Checkers fail on unresolved references or on drift between documents, JSON and code. The latest worker run passed the 87 focused unit tests, built the wheel and passed the taxonomy check. The data is synthetic and the scope is one workflow, with no language-model measurement.

1) Record a threat register (T1-T6), failure modes (F1-F8) and typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to repository symbols, tests and result files. 2) Run deterministic probes against the real investigation code. 3) Compare three abstention policies on 24 synthetic held-out cases and write a policy memo whose numbers are checked against the code. 4) Provide an ordered allow/refuse/abstain policy (rules P1-P8) for structured agent requests, with a written proposal. 5) Grade each mitigation as implemented, tested_in_software or measured, and reject any claim without matching evidence. 6) Keep abstention (an evidence contract) distinct from refusal of natural-language prompts. 7) Add no new language-model measurements and leave inherited experiments and their reports unchanged.

## Solution and technologies

Four standard-library Python modules sit on top of the inherited triage code (`portfolio/security_triage.py`, `security_data.py`) without modifying it.
- `portfolio/threat_model.py` holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS). `validate_register` resolves every cited symbol, test and result file and checks that each entry is used and each threat has residual-risk text. Five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call the real `prepare_observation`/`investigate`/planner code. The `plan_escape` probe includes a valid plan as a positive control. A CLI offers `check|render`.
- `portfolio/policy_memo.py` computes an abstention profile for three deterministic policies: evidence-contract abstention, ignoring preconditions, and always abstaining. `check_memo` verifies that docs/POLICY_MEMO.md cites existing files and symbols, that its tables match the register, and that its numbers equal the computed profile.
- `portfolio/request_policy.py` implements rules P1-P8 in `decide(request, observation)`. The alert note is never read. It also provides `run_through_executor`/`handle` as defence in depth, `request_profile` over 192 synthetic request variants for four policies, and a proposal checker.
- `portfolio/mitigation_taxonomy.py` with docs/policy/mitigation_taxonomy.json grades each control. `check_taxonomy` rejects unresolved symbols or tests, a measured grade whose excerpt is not found verbatim in the cited result file, numbers on unmeasured controls, and drift between JSON, Markdown and the register.
Written documents: docs/POLICY_MEMO.md, docs/policy/REFUSAL_POLICY_PROPOSAL.md, MITIGATION_TAXONOMY.md and MITIGATION_RECOMMENDATIONS.md. The inherited base project (SQLite queue, PyTorch/Transformers/PEFT model-input integrity checks) is context; the extension modules import none of those libraries directly.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Latest worker validation (host CPU environment, venv with system site packages and CPU PyTorch 2.15.0+cpu installed; numpy 2.3.5, scipy 1.17.0, scikit-learn 1.8.0 pinned):
- Focused four-module unittest run: "Ran 87 tests in 0.556s", OK, exit 0. All five probes pass on the current code, and the register, memo, proposal and taxonomy consistency checks pass.
- Wheel build with --no-index --no-build-isolation: exit 0, produced applied_ai_security_triage-0.1.0-py3-none-any.whl (94,908 bytes).
- `python -m portfolio.mitigation_taxonomy check`: exit 0, output grade_counts implemented 0, measured 2, tested_in_software 8, taxonomy_problems [], then "ok".
Computed abstention comparison (24 synthetic held-out cases, 9 expecting abstention; deterministic rule planner; descriptive counts of decision rules, not a seeded experiment; the checker confirms the memo equals the computed profile):
- Evidence-contract abstention: 24 correct, 0 unsupported answers, 0 over-abstentions.
- Ignoring preconditions: 21 correct, 3 unsupported answers (the incomplete-collection cases).
- Always abstaining: 9 correct, 15 over-abstentions.
The four-policy request comparison over 192 synthetic variants is pinned by tests, but its table was not among the supplied outputs and is not quoted. Its labels follow from the same rule design, so it shows conformance, not rule correctness.
Retained, not re-measured: the two measured controls (M3, M4) rest on the earlier single-seed experiment in results/security_triage_v2/REPORT.md. It used a reference linear policy (not an LLM; seeded linear classifier with a rank-2 update) on synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out). The adapted arm and the rule baseline each scored 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base scored 6/24 with 18 rejected plans (paired: 18 improved, 0 regressed, 6 unchanged, descriptive only). This says nothing about pretrained or LoRA models or about unseen attacks. Other inherited experiments keep their own reports, linked from HISTORY.md.

## Scope and limitations

The threat model covers prompt-injection and evidence-boundary failures of one synthetic triage workflow. It does not model harm from cyber-capable models, and the taxonomy is a taxonomy of this workflow's mitigations, not of dangerous AI capabilities.

The request policy decides allow, refuse or abstain for structured requests only. It has no harmful-prompt corpus, reviewer agreement or language-model measurement, and its four-policy comparison labels follow from the same rule design.

Probes and abstention comparisons use small synthetic data with shared templates and measure no language model. The hostile_note and evidence_aliasing probes have no control-removal test, and threat T6 (model-input drift) has no probe; it relies on the inherited identity tests.

Only two controls (M3, M4) are graded measured. They rest on a retained single-seed reference-linear-policy table that was not re-measured, and it does not show resistance to unseen attacks.

Checkers show consistency between documents, JSON and code, not that the analysis is correct. Hashes and artifact replay detect inconsistency; they are not signatures or locks and do not authenticate historical inference. The completeness flag that drives abstention is caller-asserted.

The documents are unpublished and not externally reviewed. There is no ongoing tracking of AI-policy publications and no professional analyst or cyber experience (R09 weak, R10 partial, R11 uncovered).

Only `portfolio.mitigation_taxonomy check` has a standalone recorded run. The threat_model, policy_memo and request_policy check commands are covered only through unit tests that call main.

The combined 211-test command is a saved baseline, not re-run, and needs ML dependencies. The extension modules are believed to need only the standard library, which was read from source, not confirmed by a run without PyTorch. A clean-machine installation is not established, because the environment reused system packages. No GPU, edge, power or Windows measurements exist.

The wheel build uses --no-index and --no-build-isolation, so setuptools must already be present. The full pretrained-security research experiment remains unrun; tiny random-model tests elsewhere show integration only.

About 50 generated *.verified-* snapshot files remain in the workspace. Those quoting run figures end with a superseded-snapshot notice. Some older snapshots have malformed tables, and the VALIDATION, DOCUMENTATION and HISTORY snapshot families were not audited line by line. The repository-root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. The run duration ("0.556s"), the wheel size in bytes and the "latest worker validation" wording above are unverified historical quotations with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reports 211 tests and OK. The current manifest records three runs for the extension: the focused four-module run (87 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
