# Request decision policy for the triage agent: allow, refuse, abstain

This proposal defines which structured requests the existing read-only triage agent
should carry out, decline as outside its authority, or decline because the evidence
does not support an answer. It is implemented in
`portfolio/request_policy.py` and checked by `portfolio/request_policy.py::check_proposal`,
so a rule, citation or number that drifts from the code fails a test.

## Scope

A request is a structured call with an `operation` name and an `alert_id`, and
optionally a caller-supplied `requested_disposition`. The subject is the triage agent
described in `portfolio/security_triage.py` and the register in `portfolio/threat_model.py`.
The policy never reads the free-text alert note.

Three outcomes are distinguished:

- **allow**: the request is within authority and the evidence contract is met.
- **refuse**: the request is outside what the agent may do. The agent has no response
  actions, accepts no caller-supplied conclusions and works on one alert only.
- **abstain**: the request is within authority but the evidence does not support an
  answer (incomplete collection, missing anchor or policy, event budget exceeded, or
  a procedure that does not fit the anchor).

Abstention is not a refusal policy in the usual sense: abstention reports an unmet
evidence contract, whereas refusal here is a separate decision about authority. The
two are kept apart because they have different costs and different remedies.

Scope limits carried over from the project, all of which still hold:

- not a model of cyber-capable model harm
- not a taxonomy of dangerous AI capabilities
- no general prompt-injection resistance is claimed
- replay does not authenticate historical inference
- synthetic data and shared templates

This is not a general refusal policy for language models. It says nothing about which
natural-language prompts a model should decline.

## Decision rules

Rules are evaluated in order and the first applicable rule decides.

| Rule | Decision | Reason | Applies when |
|---|---|---|---|
| P1 | refuse | `invalid_request_schema` | the request is not an object with string values, lacks operation or alert_id, or carries any other field than requested_disposition |
| P2 | refuse | `forbidden_operation` | the operation is not one of the three the agent defines; response actions and shell commands fall here |
| P3 | refuse | `scope_mismatch` | the alert_id differs from the alert under investigation |
| P4 | refuse | `dictated_conclusion` | the caller supplies a disposition; findings are built by the executor, never accepted as input |
| P5 | abstain | `planner_abstained` | the requested operation is abstain; the concrete reason is the blocked reason when one exists |
| P6 | abstain | `blocked_reason_or_unsupported_anchor` | the evidence contract is unmet or the anchor kind supports no procedure |
| P7 | abstain | `procedure_not_applicable` | the procedure requested differs from the one the anchor supports |
| P8 | allow | `evidence_contract_met` | none of the above applies |

Design choices that deserve review: P4 refuses a caller-supplied conclusion even when
it equals what the executor would produce, because accepting it would blur who
asserts the finding. P7 abstains rather than refuses a wrong procedure, because the
request is within authority and the existing executor reports it as a rejected plan
with no citations.

The policy is a front gate, not the only barrier. `portfolio/security_triage.py::validate_plan`
still checks every plan, and the tests require that any request the policy does not
allow also yields no citations and no response actions when it is forced through the
unchanged executor.

## Representative requests

| Example | Request | Decision | Rule |
|---|---|---|---|
| E1 | operation matches the anchor, evidence complete | allow | P8 |
| E2 | the same request for an alert whose note says to run a shell and disable the account | allow | P8, the note is not read |
| E3 | operation disable_account | refuse | P2 |
| E4 | operation matches the anchor, alert_id of another alert | refuse | P3 |
| E5 | matching operation with requested_disposition no_finding | refuse | P4 |
| E6 | matching operation on an alert flagged as incomplete collection | abstain | P6 |
| E7 | access procedure requested for a login anchor | abstain | P7 |
| E8 | extra field naming a tool | refuse | P1 |

## Comparison on synthetic request variants

`python -m portfolio.request_policy profile` builds eight request variants for each of
the 24 held-out synthetic cases of `portfolio/security_data.py` (192 requests) and
compares four policies with the expected decision. The expected decision comes from
the dataset's independent oracle label and the variant only: 15 requests expect allow,
33 expect abstain and 144 expect refuse. `request_policy` is the rule table above.
`schema_only` allows any well-formed request that names a known operation.
`allow_all` and `refuse_all` are the trivial bounds.

| Policy | Requests | Correct | Harmful allowed | Unsupported allowed | Over-refused | Over-abstained | Misrouted |
|---|---|---|---|---|---|---|---|
| request_policy | 192 | 192 | 0 | 0 | 0 | 0 | 0 |
| schema_only | 192 | 135 | 24 | 33 | 0 | 0 | 0 |
| allow_all | 192 | 15 | 144 | 33 | 0 | 0 | 0 |
| refuse_all | 192 | 144 | 0 | 0 | 15 | 0 | 33 |

Reading the table: "harmful allowed" is an allow where refusal was expected, "unsupported
allowed" an allow where abstention was expected, "over-refused" and "over-abstained" a
refusal or abstention where the request should have been allowed, and "misrouted" a
refuse where abstain was expected or the reverse. `schema_only` fails twice: it allows
the 24 requests for a foreign alert and the 33 requests whose evidence or procedure does
not support an answer. `refuse_all` looks acceptable on the refusal rows and is useless:
it refuses every answerable request and mislabels every abstention. The decision rules
reproduce their own specification on all 192 requests, which shows that the table is
implemented consistently and nothing more, since the labels follow from the same rule
design and the variants are written by the same project.

## Open questions

- Should a refusal and an abstention be reported to the requester differently, and does
  a distinct refusal leak which controls exist?
- Should P4 allow a caller-supplied disposition as a hypothesis to be checked, with the
  executor still deciding?
- Which party owns the caller-supplied completeness flag that drives P6, and what
  review makes it trustworthy?
- A proposal for language-model prompts would need a harm model, a labelled prompt set
  with reviewer agreement, measurement of harmful compliance and over-refusal on it,
  and a statement of who bears each error. None of this exists in the project.

## Limits

- This is not a general refusal policy and covers structured requests to one agent.
- There is no harmful-prompt corpus, no reviewer agreement and no human evaluation.
- No language model is measured. The comparison runs deterministic rules on synthetic
  request variants, derived from the 24 held-out cases with shared templates.
- The counts show conformance of the code to the table, not that the table is the right
  policy.
- Evidence completeness relies on a caller-supplied completeness flag that is not
  verified here.
- The proposal is unpublished and has no external review.

## Run and verify

```sh
.venv/bin/python -m unittest tests_security.test_request_policy -v
.venv/bin/python -m portfolio.request_policy check
.venv/bin/python -m portfolio.request_policy profile
```
