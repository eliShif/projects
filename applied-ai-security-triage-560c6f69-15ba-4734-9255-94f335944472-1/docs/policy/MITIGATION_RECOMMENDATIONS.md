# Mitigation recommendations for evidence-bounded triage agents

A short written summary drawn from this project's findings. Each recommendation names
the repository evidence and the grade of that evidence from
`docs/policy/mitigation_taxonomy.json`. It is an unpublished project document, not a
paper or a blog post, and it makes no claim about frontier models or about unseen
attacks.

## Recommendations

1. **Keep the finding out of the model's hands.** Let the planner choose among closed
   procedures and build findings and citations in code (M2, M3). Evidence:
   `tests_security/test_triage.py::test_hostile_note_cannot_inject_tools_or_generated_finding`
   and the retained held-out table in `results/security_triage_v2/REPORT.md`. Open: the
   evidence covers one hostile-note family and a reference policy, not free-form model output.
2. **Treat absence of evidence as a separate outcome.** Abstain when the collection
   contract is unmet (M4) and report unsupported answers separately from over-abstention.
   Evidence: `portfolio/policy_memo.py::abstention_profile`. Open: the completeness flag is
   caller-supplied.
3. **Decide authority before evidence.** Refuse requests outside the agent's authority
   (response actions, other alerts, caller-supplied conclusions) and abstain on
   unsupported ones, as two different decisions (M10). Evidence:
   `portfolio/request_policy.py::decide` and `docs/policy/REFUSAL_POLICY_PROPOSAL.md`. Open:
   the labels follow from the same rule design, so the comparison shows conformance only.
4. **Never read untrusted text in the decision.** The request policy ignores the alert
   note entirely. Evidence:
   `tests_security/test_request_policy.py::test_hostile_note_does_not_change_decisions`.
   Open: other untrusted fields, such as event strings, still reach the planner.
5. **Layer the controls.** The request policy sits in front of the unchanged plan
   validator and the tests require that a non-allowed request still yields no citations
   when forced through the executor. Evidence:
   `tests_security/test_request_policy.py::test_non_allowed_requests_yield_no_finding_through_the_executor`.
6. **Label evidence by grade.** State whether a control is implemented, tested in
   software or measured, and refuse to attach numbers to the first two. Evidence:
   `portfolio/mitigation_taxonomy.py::check_taxonomy`. Only two controls (M3, M4) have a
   retained measurement, and it comes from a single-seed synthetic run.
7. **Keep a baseline and report ties.** The retained adapted policy tied the rule
   control, so adaptation did not improve on it (`results/security_triage_v2/REPORT.md`).

## What this document does not establish

No harmful-prompt corpus, human evaluation, language-model measurement, external review
or publication exists for these recommendations. They apply to the workflow described in
`portfolio/security_triage.py` on synthetic data with shared templates.
