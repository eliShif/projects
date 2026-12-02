# Applied AI Security Triage: policy memo extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without a written, checkable analysis it is unclear which failures can occur, which controls address them, and whether a policy document still matches the code it describes. Over- and under-refusal trade-offs are also usually argued in prose, with no way to see how a decision rule changes error types.

## What it does

Policy-memo extension to Applied AI Security Triage. It provides a bounded written memo with a threat model, mitigation taxonomy, qualitative case comparison and six recommendations. A standard-library Python checker fails when the memo's citations, tables, scope statements or numbers drift from the repository. It compares three abstention policies by error type on 24 held-out synthetic cases, as an analogy and not a refusal policy. The latest worker run passed the 40 focused tests, the compile check and the memo check. The memo is unpublished and unreviewed, and the comparison is deterministic and synthetic.

1) Deliver a bounded written policy memo (docs/POLICY_MEMO.md) with a threat model, mitigation taxonomy, qualitative case comparison, six recommendations and an abstention-policy comparison. 2) Make the memo executable to check: citations, tables, scope-limit statements and numbers must agree with the repository, and drift must fail. 3) Compare three abstention policies by error type on the existing held-out synthetic cases, framed as an analogy and not as a refusal policy. 4) Change no existing code, tests, results or earlier Markdown lines.

## Solution and technologies

Additive extension of the Applied AI Security Triage project (Python standard library at run time, unittest).

- portfolio/threat_model.py: closed register of threats T1-T6, failure modes F1-F8 and mitigations M1-M9 (prevent, fail_closed, detect), with five executable probes against the real investigation code.
- portfolio/policy_memo.py: abstention_profile and score compare three policies on the 24 held-out synthetic cases: evidence-contract abstention, ignoring unmet preconditions, and always abstaining. Each case is scored as correct, unsupported answer, over-abstention or wrong. The policies reuse prepare_observation, investigate and RulePlanner. check_memo verifies required sections, cited paths and symbols (fenced blocks ignored), the threat and control tables against the register, the required scope-limit statements and the numeric profile rows. The CLI is `python -m portfolio.policy_memo check|profile`.
- docs/POLICY_MEMO.md: the memo, with a five-case qualitative comparison (failure case, control, test evidence, what stays open) and six recommendations. Each recommendation states the part its evidence does not support.
- tests_security/test_policy_memo.py: ProfileTests, MemoConsistencyTests (mutation tests of the memo) and CommandTests.
- docs/application-d3322158.md: a "Lightweight verification path" section for the standard-library route.

Python · unittest · Markdown

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Abstention-policy comparison. The method is a deterministic rule planner (RulePlanner) with three decision rules applied to the 24 held-out synthetic cases, 9 of which expect abstention. It is a single deterministic run on data with shared templates. Each row is cases / correct / unsupported answers / over-abstentions / wrong.

| Policy | Result |
|---|---|
| Evidence-contract abstention (reference rule) | 24 / 24 / 0 / 0 / 0 |
| Ignoring unmet preconditions | 24 / 21 / 3 / 0 / 0 (the three unsupported answers are the incomplete-collection cases) |
| Always abstaining | 24 / 9 / 0 / 15 / 0 |

These counts describe how the decision rules differ on this synthetic set. They say nothing about language-model behaviour, refusal of dangerous prompts or generalization. The checker verifies that the memo's table equals this computed profile.

Memo/repository consistency. In the latest worker run, `python -m portfolio.policy_memo check` exited 0 with empty memo_problems and register_problems and scope `triage_abstention_analogy_only`. This shows consistency between the memo and the repository, not that the analysis is correct.

Retained earlier measurement, not re-measured here. The memo cites results/security_triage_v2/REPORT.md. It is a single-seed run of a reference linear policy (a rank-2 update of a seeded linear classifier, not an LLM) on synthetic data with templates shared across splits, scored on the same 24 held-out cases. The adapted policy and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base policy reached 6/24 with 18 plans rejected by the executor. The paired counts are descriptive and no significance is claimed.

Other repository experiments keep their own reports and negative findings, linked from HISTORY.md, and are not summarized here.

## Scope and limitations

The abstention comparison comes from a deterministic rule planner on a small synthetic dataset with shared templates and a single run. It says nothing about language-model behaviour, refusal of dangerous prompts or generalization.

The retained 24/24 result is a single-seed reference linear policy, not an LLM or a pretrained/LoRA model. It only tied the rule baseline and was not re-measured here.

The memo checker confirms consistency between the memo and the repository, not that the analysis is correct. The memo is unpublished and has no external review.

Qualitative analysis is conceptual, built from code paths, tests and retained reports. There are no interviews or coding. The literature pointer (Greshake et al.) is motivation only, and there is no ongoing publication tracking.

Not covered: harm from cyber-capable models, a taxonomy of dangerous AI capabilities, refusal-policy proposals for prompts, and publication or delivery to customers.

Threat model scope is prompt injection and evidence boundaries of one triage workflow. Only three of five probes have control-removal tests (hostile_note and evidence_aliasing do not), and T6 (model-input drift) has no probe.

The latest validation ran only the focused standard-library tests, the compile check and the memo check. The 164-test combined run in the README comes from an earlier recorded run, was not repeated or re-verified in the latest validation, and the full ML suite was not run. PyTorch, Transformers, PEFT and SQLite are not exercised by the focused tests.

Earlier repository limitations still apply: the full pretrained-security experiment is unrun, collection completeness is caller-asserted, replay does not authenticate historical inference, hashes are not signatures, and no clean-machine installation was established (the environment reused system packages on CPU). No GPU, edge, power or Windows measurements exist.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
