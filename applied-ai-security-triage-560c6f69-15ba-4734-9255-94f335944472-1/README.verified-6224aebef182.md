# Applied AI Security Triage: threat model, request policy and graded mitigation taxonomy

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit, checkable threat model, it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift). It is also unclear which controls address them, which claims about those controls are backed by code, tests or measurements, and where a bounded request decision (allow, refuse, abstain) belongs. Written policy analysis for such a workflow can drift away from the code it describes.

## What it does

Python toolkit that checks a scoped security-triage threat model, a bounded allow/refuse/abstain request policy and an evidence-graded mitigation taxonomy against the code. Latest validation: 87 focused tests, wheel build and request_policy check all exited 0. The data are synthetic and cover one workflow, with no language-model measurements.

1) Record a scoped threat register (T1-T6), failure modes (F1-F8) and typed mitigations (M1-M9) for the prompt-injection and evidence-boundary behaviour of one read-only triage workflow, and fail when a cited symbol, test or result file is missing, unknown or unused. 2) Run deterministic probes against the real investigation code. 3) Compare abstention policies on the 24 held-out synthetic cases and check that a written memo's numbers match the computed comparison. 4) Provide a bounded request decision policy (ordered rules P1-P8: allow, refuse or abstain) for structured agent requests, with a four-policy comparison over 192 synthetic request variants. 5) Grade each mitigation as implemented, tested_in_software or measured, and reject grades without matching evidence. 6) State scope limits explicitly: this is not a refusal policy for model prompts, not a taxonomy of dangerous capabilities and not a harm model of cyber-capable systems.

## Solution and technologies

Four additive Python modules sit beside the existing Applied AI Security Triage code and import its register, triage and dataset modules without changing them. portfolio/threat_model.py holds the closed registers and validate_register. It also holds five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call the real prepare_observation/investigate/planner code, and a check/render CLI. portfolio/policy_memo.py computes a three-policy abstention comparison (evidence-contract abstention, ignoring preconditions, always abstaining) and checks docs/POLICY_MEMO.md for existing citations, register-consistent tables, required limit statements and matching numbers. portfolio/request_policy.py implements ordered rules P1-P8 that decide from request fields and the prepared observation without reading the alert note. It also has a defence-in-depth path through the unchanged executor, a four-policy profile over 192 request variants and a proposal checker for docs/policy/REFUSAL_POLICY_PROPOSAL.md. portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json (M1-M10) against the register: symbols and tests must resolve, a measured grade needs a verbatim excerpt from a result file, unmeasured entries may carry no numbers, and the Markdown table must match the JSON. Each module has a unittest file with mutation or control-removal cases.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m portfolio.request_policy check
```

## Results

Observed in the latest worker validation (CPU host, virtual environment created with system site-packages, no new dependencies installed): the focused run of four test modules (request policy, mitigation taxonomy, threat model, policy memo) exited 0 with 87 tests OK in 0.506 s. The wheel build (applied_ai_security_triage-0.1.0, offline, no build isolation) exited 0. `python -m portfolio.request_policy check` exited 0 and printed an empty proposal_problems list with scope triage_agent_requests_only, followed by ok. Design-level facts checked by software tests: the register validator rejects broken references, orphan entries and empty roots; control-removal tests make the plan_escape, scope_leakage and unsupported_negative probes fail; hostile_note and evidence_aliasing have no such test, and T6 (model-input drift) has no probe and relies on existing identity tests. Computed comparison (deterministic rule policies, 24 held-out synthetic cases, 9 expecting abstention; counts as cases / correct / unsupported answers / over-abstentions / wrong): evidence-contract abstention 24/24/0/0/0, ignoring preconditions 24/21/3/0/0 (the three unsupported answers are the incomplete-collection cases), always abstaining 24/9/0/15/0. This is a descriptive comparison of decision rules, not a seeded experiment, and the memo checker only confirms that memo numbers equal the computed ones. The 192-request, four-policy comparison is checked by tests against the documented values. Its labels follow from the same rule design, so it shows conformance and not correctness of the rules. The inherited 24/24 grounded-correct and 9/9 correct-abstention result (results/security_triage_v2/REPORT.md) belongs to a reference linear policy (rank-2 update of a seeded linear classifier, not an LLM), single seed, shared synthetic templates (32 train, 16 validation, 24 held-out). It only ties the rule baseline (24/24, 9/9), the untrained base reached 6/24 with 18 rejected plans, and it was not re-measured here. It says nothing about pretrained or LoRA language models. Earlier unrelated experiments in the repository keep their own reports and negative findings, linked from HISTORY.md.

## Scope and limitations

Probes are deterministic checks on synthetic fixtures, not a prompt-injection benchmark, and establish no general prompt-injection resistance or isolation of arbitrary Python plugins.

Only three of five probes (plan_escape, scope_leakage, unsupported_negative) have control-removal tests; hostile_note and evidence_aliasing do not, and T6 (model-input drift) has no probe.

The request policy covers structured requests to one agent. It is not a refusal policy for natural-language prompts. No harmful-prompt corpus, reviewer agreement or language-model measurement exists, and the 192-request labels follow from the same rule design (conformance only).

The threat model and taxonomy cover this workflow's controls, not harm from cyber-capable models or dangerous AI capabilities. The only measured grades (M3, M4) rest on the retained single-seed reference-policy table, which was not re-measured.

All data are synthetic with shared templates, a single seed and 24 held-out cases. The inherited 24/24 result comes from a linear reference policy that only ties the rule baseline and says nothing about pretrained or LoRA models.

Collection completeness is a caller assertion; hashes and replay detect inconsistency but neither sign provenance nor authenticate historical inference.

The memo, proposal and recommendations are unpublished, unreviewed and based on conceptual analysis rather than interviews or coding. The literature mapping is a static pointer.

Verification scope: the latest validation ran only the four-module focused tests, the wheel build and `request_policy check`. The 211-test combined output is a saved earlier result that was not re-run.

The full pretrained-security experiment remains unrun. No clean-machine or offline dependency installation is established, since the environment reused system site-packages on a CPU host. No GPU, edge, power or Windows measurements exist, and the new modules do not themselves exercise PyTorch, PEFT or safetensors.

Generated *.verified-*.md snapshot files are retained as superseded history and some still call earlier runs 'latest'. Requirement-ID tables in the docs follow different extension briefs and are labelled as such; R09 has no tracking evidence.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
