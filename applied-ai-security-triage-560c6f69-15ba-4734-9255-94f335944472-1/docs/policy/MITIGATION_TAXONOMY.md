# Evidence-graded mitigation taxonomy

This table extends the mitigation register in `portfolio/threat_model.py` with an
evidence grade per control. The data live in `docs/policy/mitigation_taxonomy.json`;
`portfolio/mitigation_taxonomy.py` fails when a cited symbol, test or result excerpt is
missing, when the table below differs from the JSON, or when a grade is not supported by
its evidence. The scope is the read-only triage workflow only. It is not a taxonomy of
dangerous AI capabilities.

## Kinds and grades

Kinds are those of the register: **prevent** removes the path, **fail_closed** rejects or
abstains when a condition is unmet, **detect** makes a change observable later.

Grades describe what evidence exists in this repository:

- **implemented**: the code exists and no software test is cited.
- **tested_in_software**: the code exists and the cited unit tests exist.
- **measured**: the control is also tested and a retained result file contains a
  quantitative observation about it, quoted verbatim in the JSON.

A grade says nothing about robustness against unseen attacks. Entries that are not
graded measured carry no quantitative claim, and the checker rejects one that does.

## Controls

| Code | Control | Kind | Grade | Implementation |
|---|---|---|---|---|
| M1 | exact_actor_time_retrieval | prevent | tested_in_software | `portfolio/security_triage.py::prepare_observation` |
| M2 | executor_built_findings | prevent | tested_in_software | `portfolio/security_triage.py::execute_investigation` |
| M3 | closed_operation_contract | fail_closed | measured | `portfolio/security_triage.py::validate_plan`, `portfolio/security_triage.py::OPERATIONS` |
| M4 | evidence_precondition_abstention | fail_closed | measured | `portfolio/security_triage.py::recommended_operation`, `portfolio/security_triage.py::policy_values` |
| M5 | snapshot_isolation | prevent | tested_in_software | `portfolio/security_triage.py::investigate` |
| M6 | strict_json_boundary | fail_closed | tested_in_software | `portfolio/common.py::strict_json_loads` |
| M7 | event_deduplication | fail_closed | tested_in_software | `portfolio/telemetry.py::normalize` |
| M8 | protocol_bound_input_hashes | detect | tested_in_software | `portfolio/model_identity.py::verify_model_identity` |
| M9 | artifact_replay | detect | tested_in_software | `portfolio/security_eval.py::replay` |
| M10 | request_decision_policy | fail_closed | tested_in_software | `portfolio/request_policy.py::decide` |

M10 is an extension control described in `docs/policy/REFUSAL_POLICY_PROPOSAL.md`; M1 to
M9 are the register entries.

## What the two measured grades rest on

M3 and M4 rest on the held-out table in `results/security_triage_v2/REPORT.md`: a
single-seed run of a reference linear policy (not a language model) on synthetic cases
with shared templates. The untrained base arm produced plans that the executor rejected
(M3), and the rule arm abstained correctly on every abstention case (M4). Neither figure
was re-measured for this taxonomy, and neither shows resistance to unseen attacks.

## Limits

- Grades are about repository evidence, not about effectiveness in deployment.
- Replay and hashes (M8, M9) detect inconsistency of artifacts; they authenticate
  neither inference nor provenance.
- The completeness flag used by M4 is supplied by the caller and is not verified.
- Synthetic data and shared templates apply to every measured entry.
