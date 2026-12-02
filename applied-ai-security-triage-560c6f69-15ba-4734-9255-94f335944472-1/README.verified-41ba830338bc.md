# Applied AI Security Triage: mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, which controls are only implemented rather than tested or measured, and whether written claims about those controls still match the code. The extension also asks what a bounded allow/refuse/abstain decision policy for structured agent requests would look like, and how it can be checked against an implementation.

## What it does

Additive extension of the Applied AI Security Triage project: an executable threat model and failure/mitigation register with five probes, an abstention-policy comparison memo, an ordered allow/refuse/abstain policy for structured agent requests compared over 192 synthetic variants, and an evidence-graded mitigation taxonomy (implemented, tested_in_software, measured). Checkers resolve every cited symbol, test, result file and excerpt and fail on drift between documents, JSON and code. The latest validation passed a four-module run of 87 unit tests, a wheel build and the taxonomy check (8 tested_in_software, 2 measured). All data is synthetic, and the scope is defensive prompt-injection and evidence-boundary failures, not a refusal policy for natural-language prompts.

1) Record threats T1-T6, failure modes F1-F8 and mitigations M1-M9 (prevent, fail_closed, detect) for the synthetic triage workflow, each tied to existing symbols, tests and result files. 2) Run executable probes against the real investigation code. 3) Write an abstention-policy comparison memo whose numbers and tables are verified against code. 4) Define an ordered allow/refuse/abstain policy (P1-P8) for structured agent requests and compare four policies on synthetic request variants. 5) Grade each mitigation as implemented, tested_in_software or measured, and fail on drift between JSON, Markdown, register and code. 6) Add no new model-quality or performance claims, and keep earlier reports and negative findings unchanged.

## Solution and technologies

Four additive Python modules in the Applied AI Security Triage repository, each with a stdlib-only unittest module and written documents. portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register, five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) and a check|render CLI; a crashing probe counts as failed. portfolio/policy_memo.py computes a three-policy abstention comparison on the 24 held-out synthetic cases and check_memo verifies docs/POLICY_MEMO.md against the register and computed numbers. portfolio/request_policy.py implements ordered rules P1-P8 (decide), never reads the alert note, forces non-allowed requests through the unchanged executor, and profiles four policies over 192 request variants (8 per held-out case). portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json: it resolves implementation and test symbols, requires a verbatim result-file excerpt for the measured grade, rejects numbers on unmeasured entries and checks the Markdown table against the JSON. Written documents live in docs/ and docs/policy/.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

The latest worker validation ran three commands, all exit 0: a focused four-module unittest run (87 tests: 18 threat-model, 22 policy-memo, 26 request-policy, 21 taxonomy), a wheel build (applied_ai_security_triage-0.1.0), and `python -m portfolio.mitigation_taxonomy check`, which reported 10 graded controls (0 implemented, 8 tested_in_software, 2 measured) and no taxonomy problems. Abstention-policy comparison (descriptive, deterministic rule planner, 24 synthetic held-out cases, 9 expecting abstention; cases / correct / unsupported answers / over-abstentions / wrong): evidence-contract abstention 24/24/0/0/0; ignoring unmet preconditions 24/21/3/0/0 (three unsupported answers on incomplete collections); always abstaining 24/9/0/15/0. These counts compare decision rules and are not a seeded experiment. The request policy was profiled over 192 synthetic request variants; its labels follow from the same rule design, so this shows conformance only. Only M3 and M4 are graded measured, and they rest on the retained single-seed reference-linear-policy table in results/security_triage_v2/REPORT.md, which was not re-measured: on 24 synthetic held-out cases (32 train / 16 validation, templates shared across splits) the adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, and the untrained base reached 6/24 with 18 plans rejected. The adapted arm only tied the rule baseline, the policy is a rank-2 linear classifier rather than an LLM, and the numbers do not show resistance to unseen attacks. Other experiments in the repository keep their own reports and are not summarised here.

## Scope and limitations

Threat model and taxonomy cover prompt-injection and evidence-boundary failures of one synthetic workflow; they are not a model of cyber-capable model harm or a taxonomy of dangerous AI capabilities.

Probes are deterministic fixtures on synthetic data, not a prompt-injection benchmark. T6 (model-input drift) has no probe, and hostile_note and evidence_aliasing have no control-removal test.

The request policy covers structured requests to one agent. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

Only M3 and M4 are graded measured, on a retained single-seed reference-linear-policy table with shared templates that was not re-measured; it does not show resistance to unseen attacks and the adapted arm only tied the rule baseline.

The documents are unpublished project writing samples without external review, interviews or coding; no publication tracking, customer delivery or professional analyst experience is evidenced.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference and are not signatures or locks. The completeness flag that drives abstention is caller-asserted.

The combined suite (scripts/test_model_identity.py) was not re-run; the only record is a saved earlier output (211 tests, `OK`; timing not quoted), and an earlier attempt exceeded a 300 s command limit.

The wheel build uses --no-index and --no-build-isolation, so it needs setuptools already installed. The install reuses system site packages, a clean-machine installation is not established, and no GPU, edge, power or Windows measurements exist.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
