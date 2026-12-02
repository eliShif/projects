# Applied AI Security Triage — threat model, mitigation taxonomy and request-policy extension

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

An LLM-assisted security-triage workflow reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence aliasing, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, and where an agent should allow, refuse or abstain on a structured request. Written policy documents about such a workflow can drift away from the code and the retained results.

## What it does

Python research-infrastructure extension for evidence-based security triage. It adds an executable threat register with deterministic probes, an evidence-graded mitigation taxonomy, a bounded allow/refuse/abstain policy for structured agent requests, and written policy documents checked against the code and retained results. The latest worker run passed the four-module focused unittest run (87 tests), built the wheel and ran the request-policy check, all with exit 0. Scope is one read-only triage workflow on synthetic data. It is not a refusal policy for language-model prompts, and no language-model quality is claimed.

1) Record threats T1-T6, failure modes F1-F8 and mitigations (typed prevent, fail_closed or detect) for prompt-injection and evidence-boundary behaviour of one read-only triage workflow, each tied to existing symbols, tests and result files. 2) Run deterministic probes against the real investigation code. 3) Grade each control as implemented, tested_in_software or measured, and reject unsupported grades or numbers. 4) Define a bounded allow/refuse/abstain policy (rules P1-P8) for structured agent requests and compare it with schema-only, allow-all and refuse-all baselines. 5) Write a policy memo, a refusal-policy proposal and mitigation recommendations whose citations, tables and numbers are checked against the code. 6) Make no new model-quality claim and leave existing code, tests and results unchanged.

## Solution and technologies

Additive Python modules that reuse the existing triage executor (`prepare_observation`, `investigate`, `validate_plan`, `recommended_operation`), the synthetic dataset and the retained results. Only the standard library and unittest are used by the new code.
- `portfolio/threat_model.py`: closed registers (failure modes F1-F8, mitigations M1-M9, threats T1-T6, scope limits), `validate_register`, five probes (`hostile_note`, `plan_escape`, `scope_leakage`, `unsupported_negative`, `evidence_aliasing`) and a `check|render` command line. The `plan_escape` probe includes a valid plan as a positive control, and a crashing probe counts as failed.
- `portfolio/policy_memo.py`: an abstention-policy comparison over the 24 held-out synthetic cases and a memo checker for cited paths and symbols, the threat and control tables, and numeric rows.
- `portfolio/request_policy.py`: ordered rules P1-P8 returning allow, refuse or abstain from the request fields and the prepared observation. The alert note is never read. A four-policy comparison runs over 192 synthetic requests (eight variants per held-out case). A proposal checker verifies the rule table and numbers.
- `portfolio/mitigation_taxonomy.py`: grades M1-M10 as implemented, tested_in_software or measured. It resolves symbols and tests, requires a verbatim result-file excerpt for the measured grade, rejects numbers on unmeasured entries and checks that the Markdown table agrees with the JSON.
- Documents: `docs/POLICY_MEMO.md`, `docs/application-d3322158.md` and `docs/policy/` (proposal, taxonomy JSON and Markdown, recommendations). Sections were appended to the README, CODE_MAP, EXERCISES, DOCUMENTATION and HISTORY.
Tests patch out the plan validator, strict JSON parsing, scoped retrieval, abstention logic, and the evidence and scope controls of the request policy, and require the matching probe or comparison to change.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m portfolio.request_policy check
```

## Results

Verified in the latest worker validation (all three commands exited 0):
- The four-module focused unittest run (threat model, policy memo, request policy, mitigation taxonomy) reported "Ran 87 tests in 0.983s" and OK. By the README breakdown this is 18 + 22 + 26 + 21 tests.
- The offline wheel build produced `applied_ai_security_triage-0.1.0-py3-none-any.whl`.
- `python -m portfolio.request_policy check` printed an empty `proposal_problems` list, scope `triage_agent_requests_only`, and `ok`.

Executed, deterministic comparison of abstention policies (24 held-out synthetic cases, 9 expecting abstention; rule planner on the existing executor; counts are correct / unsupported answers / over-abstentions / wrong):
- Evidence-contract abstention: 24 / 0 / 0 / 0.
- Ignoring unmet preconditions: 21 correct, 3 unsupported answers (the incomplete-collection cases).
- Always abstaining: 9 correct, 15 over-abstentions.
The unit tests check these counts, including that removing a precondition check changes the result. They are descriptive counts of decision rules, not a seeded experiment and not a language-model measurement.

The four-policy request comparison over 192 synthetic requests is checked against fixed expected counts. Its labels follow from the same rule design, so it shows conformance of the code to the proposal's table, not that the rules are right. No per-policy counts are restated here.

Inherited, not re-measured: the retained `results/security_triage_v2` table (single seed, synthetic data with templates shared across splits, 32 train / 16 validation / 24 held-out cases) comes from a reference linear policy (rank-2 update of a seeded linear classifier, not an LLM). The adapted policy and the rule baseline each reached 24/24 grounded-correct and the untrained base 6/24, so adaptation only tied the rule control. This is the evidence behind the taxonomy's two "measured" grades. It says nothing about pretrained or LoRA models or about resistance to unseen attacks.

## Scope and limitations

Probes are deterministic fixtures on synthetic data. They are not a prompt-injection benchmark and do not establish general prompt-injection resistance or isolation of arbitrary in-process Python plugins.

T6 (model-input drift) has no probe, and `hostile_note` and `evidence_aliasing` have no control-removal test. Hashes and replay are integrity checks, not signatures or locks, and replay does not authenticate historical inference.

The threat model and taxonomy cover failure modes and mitigations of this one workflow. They do not model harm from cyber-capable models and are not a taxonomy of dangerous AI capabilities.

The request policy applies to structured requests to one read-only agent. It is not a refusal policy for language-model prompts, and it uses no harmful-prompt corpus, reviewer agreement or language-model measurement. Its comparison checks conformance to labels that follow from the same rule design. Abstention is an evidence contract, not a refusal policy.

The collection-completeness flag that drives abstention is supplied by the caller and cannot be verified.

The retained 24/24 and 6/24 figures come from a single-seed reference linear policy (not an LLM) on synthetic data with shared templates. They were not re-measured, and the adapted policy only tied the rule baseline. A full pretrained-security experiment remains unrun.

The memo, proposal and recommendations are unpublished and have no external review. The memo uses a conceptual case comparison, with no interviews or coding. The literature mapping is a single static paper mapping, not ongoing tracking, and the checkers confirm consistency with the repository, not that the analysis is correct. Published research and delivery to customers are not covered.

Several referenced files (`security_triage.py`, `security_data.py`, `mitigation_taxonomy.json`, `REFUSAL_POLICY_PROPOSAL.md`, `docs/application-d3322158.md`) were not supplied inline for independent review. The tests that depend on them passed in the recorded run.

The validation ran in a virtual environment with system site packages and CPU PyTorch 2.15.0+cpu present. The new modules import no PyTorch, Transformers, safetensors or PEFT directly, but running without PyTorch and installation on a clean machine have not been verified. No GPU, edge, power or Windows measurements exist.

The README carries many generated 'Current verified documentation' pointers to snapshot files. This is a documentation-quality weakness only.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
