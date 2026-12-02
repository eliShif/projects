# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, whether those controls still exist in the code, and when an agent should allow, refuse or abstain. This extension adds a scoped, executable answer to those questions for the existing Applied AI Security Triage workflow.

## What it does

Additive extension of the Applied AI Security Triage project: an executable threat register (six threats, eight failure modes, nine typed mitigations) with five probes that run the real investigation code, a computed three-policy abstention comparison with a checked policy memo, an ordered allow/refuse/abstain policy for structured agent requests, and an evidence-graded mitigation taxonomy (8 tested_in_software, 2 measured). Checkers resolve every cited symbol, test, result file and excerpt, reject paths outside the repository root, and fail when documents, JSON and code drift apart. The worker run passed 92 tests, built the wheel and ran the taxonomy check with no problems. Data is synthetic and scoped to prompt-injection and evidence-boundary failures. The two measured controls rest on a retained single-seed linear-policy result that was not re-measured. Removal of builder scratch directories and preservation-script confirmation remain open before publication.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files. 2) Run executable probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases and write a checked policy memo. 4) Define ordered allow/refuse/abstain rules (P1-P8) for structured agent requests and compare four policies over 192 synthetic request variants. 5) Grade each mitigation as implemented, tested_in_software or measured, and fail when documents, JSON and code drift apart. 6) Add no new model-quality claims and leave existing code, tests and results unchanged.

## Solution and technologies

Four additive Python modules on top of the inherited triage, data and identity code, with matching unittest modules. portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call the real prepare_observation, investigate and planner code; a crashing probe counts as failed. portfolio/policy_memo.py computes the three-policy abstention comparison and checks docs/POLICY_MEMO.md (sections, cited files and symbols, tables against the register, numbers against the computed profile). portfolio/request_policy.py implements ordered rules P1-P8 that never read the alert note; handle executes only allowed requests, and non-allowed requests are also forced through the unchanged executor to confirm they yield no citations or response actions. portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json: it resolves symbols, tests and verbatim result excerpts, rejects numbers on unmeasured controls, rejects references that resolve outside the repository root (absolute paths, '..' segments, escaping symlinks), reports malformed entries instead of raising, and compares the Markdown table with the JSON. Techniques actually exercised by the extension: Python, unittest and JSON.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Verified software results (worker run): the four security test modules passed, the wheel built, and the standalone taxonomy check reported 0 implemented, 8 tested_in_software and 2 measured controls with no problems. Computed conformance (not measurements; pinned by passing tests such as test_profile_equals_documented_values, but not printed by a worker run): the abstention comparison on 24 held-out synthetic cases gives evidence-contract abstention 24 correct / 0 unsupported / 0 over-abstained; ignoring preconditions 21 correct with 3 unsupported answers (the incomplete-collection cases); always abstaining 9 correct with 15 over-abstentions. The request-policy comparison covers 192 synthetic variants (8 per held-out case); its labels derive from the same rule design, so it shows conformance to the table, not that the rules are correct. Inherited, not re-measured here: the two measured grades (M3, M4) rest on results/security_triage_v2/REPORT.md, a reference_linear_policy_not_llm (rank-2 update of a seeded linear classifier), single seed, selected step 96 of 96, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases, 9 expecting abstention). On the held-out set the adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control; the untrained base reached 6/24 with 18 failed plans. These numbers do not show prompt-injection resistance of a language model and do not describe pretrained or LoRA behaviour. Other experiments in the repository keep their own reports and negative findings, linked from HISTORY.md.

## Scope and limitations

OPEN PUBLICATION CONDITION: the builder reports scratch directories named tmp<random>/ (including tmp1hcbhjd1/retry-*) in the working tree. None of the three worker runs (tests, wheel build, taxonomy check) lists or deletes files, and no tmp* name appears in the original source inventory. The builder's trace attributes them to interrupted runs of the inherited model-identity suites; that is the builder's trace, not a verified fact. Worker commands still required, in order: (1) `find . -maxdepth 1 -type d -name 'tmp*'`; (2) delete each directory listed; (3) repeat the same `find` to show none remain; (4) `.venv/bin/python scripts/check_preservation.py`; (5) `.venv/bin/python scripts/check_layout_preservation.py`. Do not publish the tree before the raw output of all five is supplied.

The builder reports appending a `tmp*/` line to .gitignore (an inventoried file) and appending sections to README.md, CODE_MAP.md and other guides. No diff or preservation-script output confirms that the allowlists accept these edits, so the statement that no existing line was changed is not confirmed. Either revert the .gitignore line, or supply `git diff -- .gitignore` plus passing output from both preservation scripts.

The threat model covers prompt-injection and evidence-boundary threats to one synthetic triage workflow. It is not a model of harm from cyber-capable models (R06 partial), and there is no professional cyber experience or real vulnerability discovery (R05).

The taxonomy grades mitigations of one workflow; it is not a taxonomy of dangerous AI capabilities (R07 partial).

The request policy decides allow, refuse or abstain for structured requests only. It is not a refusal policy for natural-language prompts; there is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design (R08 partial).

Only two controls (M3, M4) are graded measured, from the retained single-seed reference linear policy table (not an LLM, synthetic data with shared templates), which was not re-measured. It does not show resistance to unseen attacks, and the adapted arm only tied the rule baseline.

Two of the five probes (hostile_note, evidence_aliasing) have no control-removal test, and T6 (model-input drift) has no probe; it relies on the inherited identity tests. The probes are fixtures on synthetic data, not a prompt-injection benchmark.

The standalone check commands of threat_model, policy_memo and request_policy have no separate run; only `mitigation_taxonomy check` ran standalone. The 211-test combined baseline was not re-run.

The probes, tests and profiles depend on inherited modules (security_triage, security_data, telemetry, common) whose quality was not reviewed in this validation.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference and are not signatures or locks. The completeness flag that drives abstention is caller-asserted.

The documents are unpublished project writing without external review; no publication, ongoing policy tracking (R09 weak, one static literature pointer) or professional analyst/writer experience is evidenced; R10 is partial and R11 uncovered.

Installation reused system packages in a --system-site-packages environment with CPU PyTorch; a clean-machine installation is not established. The wheel build uses --no-index and --no-build-isolation and needs setuptools already present. No GPU, edge, power or Windows measurements exist, and the full pretrained-security experiment remains unrun.

Generated *.verified-* snapshot files are historical copies of earlier document states; root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative. Snapshot families other than README and CODE_MAP were not audited line by line. docs/application-d3322158.md, DOCUMENTATION.md and HISTORY.md were not supplied, so no patches are proposed for them.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
