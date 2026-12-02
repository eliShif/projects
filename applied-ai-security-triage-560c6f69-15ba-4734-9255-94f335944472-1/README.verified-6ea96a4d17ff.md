# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit, checkable record of the threats, failure modes and controls, it is unclear which failures can occur, which controls address them, whether those controls still exist in the code, and how strong the evidence for each control is. A refusal or abstention rule is also hard to discuss when evidence-contract abstention and a request-level refusal policy are conflated.

## What it does

Python toolkit for scoped, machine-checked AI-security policy analysis of an evidence-bounded LLM security-triage workflow. It provides a threat register (6 threats, 8 failure modes, 9 typed mitigations) with executable probes against the real investigation code, a computed comparison of three abstention policies on 24 synthetic held-out cases, an ordered allow/refuse/abstain policy (P1-P8) for structured agent requests, and an evidence-graded mitigation taxonomy (10 graded controls: 0 implemented, 2 measured, 8 tested in software). Checkers fail when documents, JSON and code drift apart. The five-module test run (94 tests), wheel build and taxonomy check passed. Results are descriptive, on synthetic data; the two measured grades rest on a retained single-seed reference linear policy that only tied its rule baseline. There is no language-model, harmful-prompt or real-vulnerability measurement.

1) Record a closed register of 6 threats (T1-T6), 8 failure modes (F1-F8) and 9 typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown or unused. 2) Run deterministic probes against the real investigation code on synthetic inputs. 3) Compare three abstention policies (evidence-contract, ignore-preconditions, always-abstain) on 24 held-out synthetic cases, separating unsupported answers from over-abstentions. 4) Propose an ordered allow/refuse/abstain policy (rules P1-P8) for structured agent requests and keep it distinct from abstention. 5) Grade controls as implemented, tested_in_software or measured, and reject evidence claims the repository cannot back. The graded set has 10 controls: M1-M9 plus the M10 request policy. 6) Keep the original implementation, tests and result files unchanged and add no new performance claims.

## Solution and technologies

Standard-library Python modules added beside the existing triage workflow. portfolio/threat_model.py holds the register (THREATS, FAILURE_MODES, MITIGATIONS, SCOPE_LIMITS), validate_register and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call the existing prepare_observation/investigate/planner code; a crashing probe counts as failed. portfolio/policy_memo.py computes the three-policy abstention profile and checks docs/POLICY_MEMO.md against the code and register. portfolio/request_policy.py implements decide() with ordered rules P1-P8 (refuse for requests outside the agent's authority, abstain for unmet evidence contract), never reads the free-text alert note, and feeds non-allowed requests through the unchanged executor to require no citations and no response actions; it also computes a four-policy comparison over 192 synthetic request variants (8 per held-out case). portfolio/mitigation_taxonomy.py with docs/policy/mitigation_taxonomy.json grades each control and rejects unresolved symbols or tests, grades without evidence, a measured excerpt missing verbatim from the cited result file, numbers on unmeasured controls, drift between JSON, Markdown and register, and reference paths that escape the repository (absolute, '..', symlinks). Each module has a check CLI that prints a JSON report and ok/failed.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Observed in the validation run: the five-module unittest command (preservation, threat model, policy memo, request policy, mitigation taxonomy) printed 'Ran 94 tests in 0.766s' and OK (exit 0); the observed output records only the total, and the per-module split (2/20/22/26/24) comes from project documents and sums to 94. The wheel build exited 0. `python -m portfolio.mitigation_taxonomy check` exited 0 and printed grade_counts implemented 0, measured 2, tested_in_software 8, taxonomy_problems [] and ok; the counts sum to 10 because the M10 request policy is graded alongside M1-M9. Computed descriptive comparison (deterministic rules, 24 held-out synthetic cases, 9 expecting abstention, checked against the memo by tests that passed): evidence-contract abstention 24 correct, 0 unsupported, 0 over-abstained; ignoring preconditions 21 correct with 3 unsupported answers (the incomplete-collection cases); always abstaining 9 correct with 15 over-abstentions. These show the code conforms to its own rules, not that the rules are correct. Retained, not re-measured: results/security_triage_v2/REPORT.md, a reference linear policy (rank-2 update of a seeded linear classifier, not an LLM), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out). Metrics: grounded-correct cases and correct abstentions. Adapted 24/24 and 9/9, rule baseline 24/24 and 9/9, untrained base 6/24 and 0/9 with 18 plans rejected by the executor. Adaptation only tied the rule baseline; this is the sole basis for the two 'measured' grades (M3, M4) and does not show resistance to unseen attacks or pretrained/LoRA model behaviour. Earlier experiments in the repository keep their own reports and are not summarised here.

## Scope and limitations

The probes are deterministic fixtures on synthetic data, not a prompt-injection benchmark. Only three of five probes (plan_escape, scope_leakage, unsupported_negative) have control-removal tests; hostile_note and evidence_aliasing do not, and T6 (model-input drift) has no probe and relies on the existing identity tests.

The threat model and taxonomy cover prompt-injection and evidence-boundary failures of one synthetic triage workflow. They do not model harm from cyber-capable models and are not a taxonomy of dangerous AI capabilities (R06, R07 partial).

The request policy covers structured requests to one agent, not natural-language model prompts. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

Only M3 and M4 are graded measured, resting on the retained single-seed reference linear policy table (synthetic data, shared templates, tied the rule baseline), which was not re-measured.

No standalone run exists for the threat_model, policy_memo and request_policy check commands; only mitigation_taxonomy check was run on its own.

The 216-test figure for scripts/test_model_identity.py comes from project documents and was not observed or re-run in the current validation; the combined command needs optional ML dependencies and exceeded a command time limit in an earlier attempt.

CPU PyTorch 2.15.0+cpu was installed in the validation environment. From reading the source, the new modules appear to import only the standard library, but running without PyTorch was not verified. No clean-machine installation is established.

The wheel build uses --no-index and --no-build-isolation and needs setuptools already present.

validate_register in threat_model.py resolves cited paths without confining them to the repository, unlike mitigation_taxonomy.py; left unchanged because a new test would alter the recorded test count.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference. The completeness flag that drives abstention is caller-asserted.

Documents are unpublished and externally unreviewed; no publication, news tracking or professional analyst experience is evidenced (R09 weak, R10 partial, R11 uncovered).

Historical, from the 1 November 2026 layout-repair environment and not the current one: a 95-test combined run and four socket-creation errors in the full inherited suite. They are retained in their own report.

Generated *.verified-* snapshots contain superseded counts in their bodies; the root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative. Leftover tmp* scratch directories from earlier interrupted runs should be removed from any published tree.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
