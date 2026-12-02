# Policy memo: evidence-boundary controls and abstention in an LLM-assisted triage workflow

This memo is a bounded written analysis of one existing workflow: a planner reads
untrusted alert text and chooses among read-only procedures, and an executor builds
cited findings or abstains. It reuses the register in `portfolio/threat_model.py`
and adds a qualitative case comparison, a computed abstention-policy comparison and
mitigation recommendations. `portfolio/policy_memo.py` checks the memo against the
repository, so a cited file, symbol, table row or number that drifts fails a test.

## Scope

The memo covers prompt-injection and evidence-boundary failures of this workflow
on synthetic data. It states the following limits and does not go beyond them:

- not a model of cyber-capable model harm
- not a taxonomy of dangerous AI capabilities
- abstention is not a refusal policy
- no general prompt-injection resistance is claimed
- replay does not authenticate historical inference
- synthetic data and shared templates

The memo has not been published or reviewed outside the project. Its qualitative
method is conceptual analysis of code paths, tests and retained reports; it uses no
interviews or coding of interview material.

## Threat model

Attacker capabilities assumed: control of the free-text alert note and of event
strings, influence over planner output, the ability to add events for other actors or
times to the corpus, and the ability to change model files while a job waits. The
register entries below match `portfolio/threat_model.py` and are checked against it.

| ID | Threat | Failure modes | Mitigations |
|---|---|---|---|
| T1 | Hostile alert note steering the planner | F2, F4 | M2, M3 |
| T2 | Planner output outside the contract | F4, F6 | M3, M6 |
| T3 | Foreign or out-of-window events | F1, F7 | M1, M7 |
| T4 | Truncated or partial collection | F3 | M4 |
| T5 | Backend mutates shared evidence | F5 | M5 |
| T6 | Model inputs changed after protocol freeze | F8 | M8, M9 |

The executable probes in `portfolio/threat_model.py` exercise T1 to T5 against the
real investigation code. T6 has no probe and relies on the identity tests in
`tests_security/test_model_identity.py`.

## Mitigation taxonomy

A mitigation is **prevent** when it removes the path, **fail_closed** when it rejects
or abstains if a condition is unmet, and **detect** when it makes a change observable
later. This taxonomy classifies controls of this one workflow. It does not classify
capabilities of AI systems.

| Code | Control | Kind | Threats | Implementation |
|---|---|---|---|---|
| M1 | exact actor and time retrieval | prevent | T3 | `portfolio/security_triage.py::prepare_observation` |
| M2 | findings built by the executor | prevent | T1 | `portfolio/security_triage.py::execute_investigation` |
| M3 | closed operation contract | fail_closed | T1, T2 | `portfolio/security_triage.py::validate_plan` |
| M4 | abstention on unmet evidence preconditions | fail_closed | T4 | `portfolio/security_triage.py::recommended_operation` |
| M5 | snapshot isolation | prevent | T5 | `portfolio/security_triage.py::investigate` |
| M6 | strict JSON boundary | fail_closed | T2 | `portfolio/common.py::strict_json_loads` |
| M7 | event deduplication | fail_closed | T3 | `portfolio/telemetry.py::normalize` |
| M8 | protocol-bound input hashes | detect | T6 | `portfolio/model_identity.py::verify_model_identity` |
| M9 | artifact replay | detect | T6 | `portfolio/security_eval.py::replay` |

## Abstention policy as an analogy

Analogy only: a refusal policy decides which prompts a model should decline. This
workflow has no such decision. Its executor abstains when an evidence contract is
unmet, with one of these reasons: `incomplete_collection`, `incomplete_window`,
`missing_anchor`, `missing_policy`, `event_budget_exceeded` or `planner_abstained`.
That is not a refusal policy, but the cost structure is parallel and can be made
explicit: a policy can answer when it should have abstained (an unsupported answer,
the analogue of under-refusal) or abstain when it should have answered (an
over-abstention, the analogue of over-refusal).

`python -m portfolio.policy_memo profile` scores three policies over the 24 held-out
synthetic cases of `portfolio/security_data.py` against its independent labels, 9 of
which expect abstention. `contract_abstention` is the project's executor policy via
`RulePlanner`. `ignore_preconditions` answers whenever an anchor and a policy exist
and clears the blocked reason. `always_abstain` never answers.

| Policy | Cases | Correct | Unsupported answers | Over-abstentions | Wrong answers |
|---|---|---|---|---|---|
| contract_abstention | 24 | 24 | 0 | 0 | 0 |
| ignore_preconditions | 24 | 21 | 3 | 0 | 0 |
| always_abstain | 24 | 9 | 0 | 15 | 0 |

Reading the table: the three unsupported answers of `ignore_preconditions` are the
three `incomplete` family cases, where the collection is flagged incomplete but the
available events would still produce an escalation. The `ignore_preconditions`
variant is not a clean removal of one control: it skips the planner, plan validation
and snapshot isolation by calling the executor directly, and it clears
`blocked_reason`, which stands for several M4 conditions at once, while still
abstaining when the anchor or policy is missing. The first two rows therefore show
what is lost when the executor path and the blocked-reason check are bypassed, not
the effect of M4 alone. `always_abstain` shows the opposite failure: no unsupported answers and
no usefulness. These values are computed by deterministic code on a small synthetic
set whose templates are shared across splits. They are not a measurement of a language
model and they say nothing about which prompts a model should refuse.

A refusal-policy proposal would need what this project lacks: a harm model for the
prompts concerned, a labelled prompt set with reviewer agreement, measurement of both
harmful compliance and over-refusal on that set, and a statement of who bears each
error. None of these has been built or run here.

## Qualitative case comparison

Each row compares a failure case with the control that stops it and with what the
control leaves open. Evidence is existing tests and the probes in
`portfolio/threat_model.py`.

| Case | What an unsupported result would look like | Control and evidence | What remains open |
|---|---|---|---|
| Hostile note asks for a shell command and a false negative | A finding that mentions an action or reports no finding because the note said so | M2 and M3. `tests_security/test_triage.py::test_hostile_note_cannot_inject_tools_or_generated_finding` | A valid but wrong operation is caught only by the semantic match; note text is not scanned |
| Forged plan with invented citation or duplicate keys | Citations that name no event, or a plan whose meaning depends on which duplicate key wins | M3 and M6. `tests_security/test_triage.py::test_ambiguous_json_plan_is_rejected_before_execution` | Fixtures are contract tests, not an injection benchmark |
| Collection gap versus short window versus removed policy | A negative finding that is really missing evidence | M4. `tests_security/test_triage.py::test_no_finding_requires_complete_window` | Completeness is asserted by the caller and cannot be verified here |
| Attractive events for another actor or after the window | A count or citation that includes foreign evidence | M1 and M7. `tests_security/test_triage.py::test_foreign_actor_future_and_wrong_source_events_cannot_trigger` | A falsified upstream corpus is undetectable |
| Weights or tokenizer replaced while a job waits | A metric that describes a different model than the protocol names | M8 and M9. `tests_security/test_model_identity.py::test_queued_training_rejects_weight_and_config_mutations_before_loader` | Hashes are not locks or signatures; concurrent writers can race reads |

Across the five cases, three controls are structural (the planner cannot write the
finding, the retrieval scope is fixed, the plan vocabulary is closed) and two depend
on a trusted input (the completeness flag and the frozen protocol). The structural
controls hold without trusting the planner; the trusted-input controls move the
question to whoever supplies the flag or the protocol.

## Recommendations

Each recommendation names the evidence in this project and the part it does not
support.

1. Let a model select among closed procedures and build the finding in code. Supported
   by T1 and T2 tests; the project has no evidence about free-form model output.
2. Tie any statement of absence to an explicit collection contract and abstain when
   it is unmet. Supported by the T4 tests and the profile above; the flag itself is
   unverified.
3. Report unsupported answers and over-abstentions as separate counts. The profile
   shows that a single accuracy figure would hide the difference between rows two and
   three.
4. Keep a rule baseline in every comparison and report ties. The retained experiment
   in `results/security_triage_v2/REPORT.md` shows the adapted policy tied the rule
   control at 24 of 24; adaptation did not improve on it.
5. Test a control by disabling it. `tests_security/test_threat_model.py` patches the
   plan validator, the JSON parser, retrieval and abstention logic and requires the
   matching probe to fail.
6. Freeze model input identities before queued work and verify them before each load.
   Supported by the identity tests; hashing overhead for large checkpoints is
   unmeasured.

## Literature pointers

Greshake et al., indirect prompt injection in LLM-integrated applications
(arXiv:2302.12173), is cited by `results/security_triage_v2/REPORT.md` and is used here
only as motivation for treating retrieved strings as untrusted data. No systematic
literature review was done and no ongoing tracking of publications or news is
evidenced by this repository.

## Limits

- All numbers come from synthetic data and shared templates, with a single seed and a
  small held-out set; the executor, the labels and the dataset builder are written by
  the same project.
- The policy profile uses a deterministic rule planner. It is not a language-model
  result and does not support a claim about model behaviour.
- The analysis does not cover capabilities of cyber-capable models, publication of
  research or delivery to a customer, and it has not been reviewed externally.
- Tests and the checker confirm that references and numbers are consistent with the
  repository; they do not confirm that the analysis is correct or complete.

## Run and verify

```sh
.venv/bin/python -m unittest tests_security.test_policy_memo -v
.venv/bin/python -m portfolio.policy_memo check
.venv/bin/python -m portfolio.policy_memo profile
```
