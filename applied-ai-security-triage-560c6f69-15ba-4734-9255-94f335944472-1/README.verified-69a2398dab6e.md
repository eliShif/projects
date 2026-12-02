# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

LLM-assisted security triage reads untrusted text, such as alert notes and event strings, and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence aliasing, model-input drift). It is also unclear which controls address them, whether those controls still exist in the code, and how strong the evidence for each control is. A separate question is how to separate refusing a request outside an agent's authority from abstaining when the evidence is insufficient. This extension of the Applied AI Security Triage project addresses those questions for one synthetic, read-only triage workflow.

## What it does

Executable threat model, abstention-policy memo, allow/refuse/abstain request policy and evidence-graded mitigation taxonomy for a synthetic, read-only AI security-triage agent, written in standard-library Python. Machine checkers keep the documents consistent with the code. The latest worker run passed a five-module unittest run (94 tests), the wheel build and the taxonomy check. Quantitative comparisons are descriptive and synthetic, and the only measured grades rest on a retained single-seed reference-linear-policy result. No language-model, cyber-capability or harmful-prompt evaluation was done.

1) Record a closed register of 6 threats (T1-T6), 8 failure modes (F1-F8) and 9 typed mitigations (M1-M9: prevent, fail_closed, detect), each tied to existing implementation symbols, tests and result files, and fail when a reference is missing or unused. 2) Run executable probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases in a written memo whose numbers are checked against the code. 4) Define an ordered allow/refuse/abstain policy (rules P1-P8) for structured agent requests. 5) Grade every mitigation as implemented, tested_in_software or measured, and reject unsupported grades. 6) Keep abstention (an evidence contract) clearly separate from a refusal policy for natural-language model prompts. 7) Leave existing modules, tests and result files unchanged and retain earlier negative findings.

## Solution and technologies

Four standard-library Python modules sit beside the existing triage, data and identity code. `portfolio/threat_model.py` holds the register (`THREATS`, `FAILURE_MODES`, `MITIGATIONS`, `SCOPE_LIMITS`), `validate_register` and five probes (`hostile_note`, `plan_escape`, `scope_leakage`, `unsupported_negative`, `evidence_aliasing`). A crashing probe counts as a failure. `portfolio/policy_memo.py` computes the three-policy abstention profile (evidence-contract abstention, ignoring preconditions, always abstaining) and `check_memo` verifies docs/POLICY_MEMO.md against the code and register. `portfolio/request_policy.py` implements `decide` with eight ordered rules P1-P8. It separates refusal for requests outside the agent's authority (schema, forbidden operation, foreign alert, dictated conclusion) from abstention for unmet evidence. It never reads the alert note, passes requests through the unchanged executor, and scores four policies on 192 request variants (8 per held-out case). `portfolio/mitigation_taxonomy.py` checks docs/policy/mitigation_taxonomy.json and its Markdown table. It resolves symbols and tests, requires a verbatim excerpt from a result file for the measured grade, rejects numbers on unmeasured controls, and confines all referenced paths to the repository root (absolute paths, '..' and escaping symlinks are rejected). Each module has a `check` command and a matching test file under tests_security/. Documents are under docs/ and docs/policy/.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Latest worker validation (host with CPU PyTorch 2.15.0+cpu, numpy 2.3.5, scipy 1.17.0, scikit-learn 1.8.0): a focused run of five unittest modules (preservation, threat model, policy memo, request policy, mitigation taxonomy) ran 94 tests in 1.164 s and passed (exit 0). The wheel build for `applied-ai-security-triage` 0.1.0 succeeded (exit 0). `python -m portfolio.mitigation_taxonomy check` exited 0 with no problems and grade counts of 0 implemented, 8 tested_in_software and 2 measured. These are software-consistency results, not model-quality measurements.

Descriptive policy comparisons (deterministic rules, synthetic data, shared templates, not language-model measurements): on the 24 held-out cases (9 expect abstention) the abstention-policy comparison gives these results, as correct / unsupported answers / over-abstentions. Evidence-contract abstention scores 24/0/0. Ignoring unmet preconditions scores 21/3/0; the three unsupported answers are the incomplete-collection cases. Always abstaining scores 9/0/15. The four-policy request comparison over 192 variants is checked against the proposal's table. Its labels follow from the same rule design, so it shows conformance, not that the rules are right.

Retained, not re-measured: the only measured grades (M3, M4) rest on results/security_triage_v2/REPORT.md. That report covers a reference linear policy, not an LLM: a seeded linear classifier with a rank-2 update, single seed, synthetic data with templates shared across splits (32 train, 16 validation, 24 held-out). The adapted arm and the rule baseline each reached 24/24 grounded-correct and 9/9 correct abstentions, so adaptation only tied the rule control. The untrained base reached 6/24 with 18 rejected plans. These numbers say nothing about pretrained or LoRA models or about resistance to unseen attacks.

The extension adds no pretrained-model, LoRA, edge, power or Windows measurements. A full pretrained-security experiment remains unrun. Earlier experiments in the repository keep their own reports and negative findings, which are linked from HISTORY.md.

## Scope and limitations

The probes are deterministic fixtures on synthetic data, not a prompt-injection benchmark. Only three of the five probes (plan_escape, scope_leakage, unsupported_negative) have control-removal tests. T6 (model-input drift) has no probe and is covered by the existing identity tests.

The threat model covers prompt-injection and evidence-boundary failures of one synthetic triage workflow. It does not model harm from cyber-capable models, so it is only a partial match for that kind of threat modelling.

The taxonomy grades mitigations of one workflow. It is not a taxonomy of dangerous AI capabilities.

The request policy covers structured requests to one agent. It is not a refusal policy for natural-language prompts. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and the four-policy comparison labels follow from the same rule design.

Only two controls (M3, M4) are graded measured. They rest on a retained single-seed reference-linear-policy table that was not re-measured. It uses synthetic data with shared templates, only ties the rule baseline, and does not show resistance to unseen attacks or describe any pretrained or LoRA model.

A full pretrained-security experiment remains unrun. Tiny random-model tests elsewhere in the repository show integration only.

Hashes and artifact replay detect inconsistency. They do not authenticate historical inference and are not signatures or locks. The completeness flag that drives abstention is asserted by the caller and is not verified.

The documents are unpublished and have had no external review. They are conceptual analysis without interviews or coding. The literature mapping is one static pointer, with no ongoing tracking of publications. The checkers confirm consistency with the repository, not that the analysis is correct.

The threat_model, policy_memo and request_policy check commands have no standalone recorded run, and the combined 216-test baseline was not re-run in this validation.

The extension modules import only the standard library; this was read from the source, not confirmed by a run. The environment reused system packages and installed CPU PyTorch, numpy, scipy and scikit-learn, and the wheel build needs setuptools already present. A clean-machine installation is not established, and no GPU, edge, power or Windows measurements exist.

Retained *.verified-* snapshot files are historical copies. They may still quote older counts in their bodies. README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative. Leftover tmp* scratch directories from interrupted earlier suite runs are not results of this extension and should be removed from any published tree.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
