# Applied AI Security Triage: policy memo, threat model and abstention-policy comparison

LLM-assisted security triage reads untrusted text such as alert notes and event strings and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, and how abstention trades off against unsupported answers. This extension of the Applied AI Security Triage project adds a scoped, executable threat model, a mitigation taxonomy and a written policy memo whose references and numbers are checked mechanically against the repository.

## What it does

Executable threat model, mitigation taxonomy and abstention-policy memo for an evidence-bounded LLM security-triage workflow in Python. A validated register of six threats, eight failure modes and nine typed mitigations is backed by five deterministic probes. A policy memo compares three abstention policies on 24 synthetic held-out cases, and its references and numbers are checked mechanically against the code. A 40-test run, the wheel build and the memo check all passed. Scope is prompt injection and evidence boundaries only, on synthetic data, with no language-model measurement.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect) for the prompt-injection and evidence-boundary behaviour of one triage workflow. 2) Tie every entry to existing implementation symbols, tests and result files, and fail when a reference is missing, unknown, unused or empty. 3) Run executable probes against the real investigation code on crafted hostile inputs. 4) Compare three abstention policies (evidence-contract abstention, ignoring preconditions, always abstaining) on 24 held-out synthetic cases, counting correct, unsupported-answer, over-abstention and wrong decisions, as an analogy for over- and under-refusal trade-offs. 5) Write a policy memo and research note whose paths, symbols, table rows and numbers are verified by a checker. 6) Add no new performance claims about language models. Existing code, tests and results were reported unchanged by the builder, which could not diff against the original Markdown.

## Solution and technologies

portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS) and validate_register. The validator returns a list of problems. It checks that cited symbols, test methods and result files exist, that codes resolve, that no taxonomy entry is unused, that mitigation kinds are known, that residual-risk text is present and that the root is not empty. Five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) call the existing prepare_observation, investigate and planner code on crafted inputs derived from the existing dataset builder. A crashing probe counts as failed, and plan_escape includes a valid plan as a positive control. A CLI (python -m portfolio.threat_model check|render) validates the register and runs the probes. portfolio/policy_memo.py provides abstention_profile and score, which run prepare_observation, investigate and RulePlanner over the held-out split and count four decision outcomes for three policies. It also provides check_memo, which verifies required sections, cited paths and symbols (fenced blocks ignored), threat and control tables against the register, scope-limit statements and the numeric profile rows. Its CLI offers check and profile. The written artifacts are docs/POLICY_MEMO.md and docs/application-d3322158.md. Technologies for this component: Python and unittest. The new modules and tests contain no SQLite code, and SQLite belongs to the wider repository pipeline.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Verified in this validation: the focused run of tests_security.test_threat_model and tests_security.test_policy_memo (18 + 22 tests) finished OK (exit 0, 40 tests in 0.265 s). The wheel build succeeded (applied_ai_security_triage-0.1.0, exit 0). `python -m portfolio.policy_memo check` exited 0 with empty memo_problems and register_problems, scope triage_abstention_analogy_only, and printed ok. These results show the code ran and the memo matched the repository. They do not show the analysis is correct. Abstention-policy comparison (method: deterministic rule planner, RulePlanner, with the memo checker confirming that the memo table equals the computed profile; dataset: the 24 held-out synthetic cases of the existing builder, 9 expecting abstention; single deterministic pass, no seeds). Columns are cases / correct / unsupported answers / over-abstentions / wrong. Evidence-contract abstention: 24/24/0/0/0. Ignoring unmet preconditions: 24/21/3/0/0 (the three unsupported answers are the incomplete-collection cases). Always abstaining: 24/9/0/15/0. The ignore-preconditions variant skips the planner, plan validation and snapshot isolation and clears blocked_reason, so the table does not isolate a single control. Retained earlier measurement, not re-measured here (source results/security_triage_v2/REPORT.md): a seeded reference linear policy (rank-2 update, not an LLM), single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 plans rejected. These numbers say nothing about pretrained or LoRA language models or general prompt-injection resistance. Larger combined-run figures (164 tests, 243.168 s, 126.676 s, 142 and 124 tests) that appear in earlier documentation are quoted, are not verified by this validation's artifacts and are not used as evidence. Other inherited experiments keep their own reports and negative findings, linked from HISTORY.md, and are not summarised here.

## Scope and limitations

Probes and the abstention comparison use small synthetic data (24 held-out cases, 9 expecting abstention) with shared templates. They are not a prompt-injection benchmark and give no evidence of general robustness. They measure no language model.

Abstention is an evidence contract and not a refusal policy. The ignore_preconditions variant bypasses the planner, plan validation and snapshot isolation, so the policy table does not isolate M4.

The threat model covers prompt-injection and evidence-boundary failures of one triage workflow only. It does not model harm from cyber-capable models and has no taxonomy of dangerous AI capabilities.

T6 (model-input drift) has no probe and relies on existing identity tests. The hostile_note and evidence_aliasing probes have no control-removal test.

The checker confirms consistency between memo and repository, not that the analysis is correct. The memo is unpublished and has had no external review. It uses conceptual analysis, with no interviews or formal qualitative coding. The literature section is a static motivation pointer with no ongoing tracking.

The retained 24/24 and 6/24 results come from a single-seed linear reference policy on synthetic data, were not re-measured, and say nothing about pretrained or LoRA models. The full pretrained-security experiment remains unrun, and tiny random-model tests show integration only.

Hashes are integrity checks, not signatures or locks. Collection completeness is a caller assertion. Artifact replay does not authenticate historical inference.

Validation used an offline install into a system-site-packages virtual environment with CPU PyTorch 2.15.0+cpu, so no clean-machine install, GPU, edge, power or Windows measurement exists. Running the new modules without PyTorch has not been verified.

The combined command scripts/test_model_identity.py was not run in this validation. Its 164-test and runtime figures in older documents are quoted, unverified, and not used as evidence. Documentation edits below correct README.md and CODE_MAP.md only.

docs/application-d3322158.md, DOCUMENTATION.md, HISTORY.md and docs/POLICY_MEMO.md were not supplied as text. The extension report says the 243.168 s figure was written into docs/application-d3322158.md and that clarifying notes were added to DOCUMENTATION.md and HISTORY.md. Any remaining 164-test, 243.168 s, 'recorded baseline run' or 'about four minutes' wording there is therefore unpatched here. It needs the same relabelling, as quoted from earlier documentation and not verified, followed by a re-run of the 40-test command. The research-note test reads docs/application-d3322158.md, so its required identifiers, scope limits and abstention reasons must be kept.

Generated *.verified-*.md snapshots are traceability copies that were not patched and some retain older wording (126.676 s, 142 tests, 164 tests). README.md and CODE_MAP.md state that the repository-root files are authoritative.

The statement that no existing module, test or result was modified is the builder's report. No diff against the original Markdown was available.

Stray tmp*/ test directories in the project root come from the existing ML identity suites and should be excluded from the publication set.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
