# Applied AI Security Triage (policy extension: request decision policy and evidence-graded mitigation taxonomy)

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

LLM-assisted security triage reads untrusted alert text and produces findings. A system like this needs an explicit, checkable rule for which structured requests the agent may serve (allow), which fall outside its authority (refuse) and which it cannot support with evidence (abstain). It also needs a way to say how strong the evidence is behind each claimed mitigation, so that "implemented", "covered by software tests" and "measured" are not conflated.

## What it does

Additive extension of a read-only security-triage agent: an executable allow/refuse/abstain policy (ordered rules P1-P8) for structured requests, a four-policy comparison over 192 synthetic variants, and an evidence-graded mitigation taxonomy (implemented, tested_in_software, measured). The policy documents are checked mechanically against the code. The latest worker validation ran 87 focused tests, a wheel build and the request-policy check, all exit 0. Scope is one agent and one workflow, not a general language-model refusal policy.

1) Add an executable allow/refuse/abstain decision policy for structured requests (operation, alert ID, optional caller-supplied disposition) to the existing read-only triage agent, using ordered rules P1-P8 that never read the free-text alert note. 2) Compare four decision policies on synthetic request variants and separate harmful-allowed, unsupported-allowed, over-refused, over-abstained and misrouted errors. 3) Grade mitigations M1-M9 plus extension control M10 as implemented, tested_in_software or measured, and require a verbatim result excerpt for the measured grade. 4) Provide short written policy documents (refusal-policy proposal, taxonomy table, seven mitigation recommendations) whose citations, rule tables and numbers are checked mechanically against the code. 5) Leave the existing triage code, tests and results unchanged and add no new model measurements.

## Solution and technologies

Additive Python (standard library) modules importing the existing triage, dataset and threat-register code unchanged. portfolio/request_policy.py holds RULES (P1-P8: schema, forbidden operation, scope mismatch, dictated conclusion, planner abstention, unmet evidence contract, wrong procedure) and decide(request, observation). handle/run_through_executor feed a request to the unchanged investigate executor, so a non-allowed request yields no citations. build_requests creates eight request variants per held-out case (192 requests over 24 cases), labelled from the dataset oracle. request_profile/score compare four policies and classify error types. check_proposal verifies docs/policy/REFUSAL_POLICY_PROPOSAL.md (required sections, cited paths and symbols, rule table equal to RULES, limit statements, numeric table equal to the computed profile). CLI: python -m portfolio.request_policy check|profile. portfolio/mitigation_taxonomy.py with docs/policy/mitigation_taxonomy.json grades M1-M10; check_taxonomy resolves implementation and test symbols, compares entries with the threat register, rejects numbers on unmeasured controls and a measurement on a merely tested control, and requires a verbatim excerpt for the measured grade. MITIGATION_TAXONOMY.md is checked against the JSON, and MITIGATION_RECOMMENDATIONS.md is checked for existing citations and limit statements. Two new test modules cover success and failure paths. The new modules do not import PyTorch, Transformers, safetensors or PEFT; those belong to the parent project.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --isolated --disable-pip-version-check install --no-index --no-cache-dir --no-build-isolation --no-deps .
.venv/bin/python -m portfolio.request_policy check
```

## Results

Latest worker validation (host, CPU Python environment): the four focused test modules (new request-policy and taxonomy modules plus the existing threat-model and policy-memo modules) ran 87 tests with OK, exit 0. The wheel build (applied_ai_security_triage-0.1.0) exited 0. `python -m portfolio.request_policy check` exited 0 with an empty proposal_problems list and scope triage_agent_requests_only. These are software-test and consistency results: the tests pin the documented comparison counts, and mutation tests that remove the evidence precondition or the scope rule change those counts. The comparison covers 192 synthetic request variants (8 variants x 24 held-out cases). The request policy matched all 192 labels. The other three comparison policies scored 135, 15 and 144 of 192 in the order listed in the proposal. This is conformance of deterministic rules to labels derived from the same design; it does not measure a language model or unseen attacks. The taxonomy grades M3 and M4 as measured, based on an inherited result, not re-measured here, from results/security_triage_v2/REPORT.md. That result comes from a reference linear policy (a rank-2 update of a seeded linear classifier, not an LLM), a single seed, and synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out cases, 9 expecting abstention). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 rejected plans. These numbers say nothing about pretrained or LoRA models. The other eight controls are graded tested_in_software only. Other repository experiments keep their own reports and negative findings and are not summarized here.

## Scope and limitations

The request policy covers structured requests (operation, alert ID, optional caller-supplied disposition) to one read-only agent. It is not a general refusal policy for language models. No harmful-prompt corpus, reviewer agreement or language-model measurement exists.

The four-policy comparison runs deterministic rules on synthetic variants of the 24 held-out cases with shared templates. Its labels follow from the same rule design, so it shows conformance of the code to the proposal's table, not that the rules are right or that they resist unseen attacks.

Evidence grades describe repository evidence only. The two measured grades (M3, M4) rest on a retained single-seed reference-linear-policy result that was not re-measured, and adaptation only tied the rule baseline at 24/24.

No threat model of cyber-capable model harm and no taxonomy of dangerous AI capabilities exist. The written documents are unpublished and have not been externally reviewed. No ongoing tracking of publications is claimed.

Three of five threat-model probes have control-removal tests (plan_escape, scope_leakage, unsupported_negative); hostile_note and evidence_aliasing do not, and T6 (model-input drift) has no probe. The probes are fixtures on synthetic data, not a prompt-injection benchmark.

The latest validation ran four focused test modules, the wheel build and request_policy check. The combined regression command and the ML identity suites were not re-run, and request_policy profile and a standalone mitigation_taxonomy check have no separate run record.

The full pretrained-security research experiment remains unrun. The new modules do not exercise PyTorch, Transformers, safetensors or PEFT.

Hashes are integrity checks, not signatures or locks. Replay does not authenticate historical inference. Collection completeness, which drives abstention, is caller-asserted and not verified.

No independent clean-machine installation has been established; the offline install reuses system site-packages (including setuptools) through the virtual environment. No edge-device, power or Windows measurements exist.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
