# Applied AI Security Triage: threat register, mitigation taxonomy and request-policy extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Without an explicit threat model it is unclear which failures can occur (scope leakage, injected instructions, unsupported "no finding" claims, plan escape, evidence mutation, model-input drift), which controls address them, whether the claimed controls still exist in the code, and how an abstention rule differs from a refusal rule. This component adds a scoped, executable threat model, mitigation taxonomy and request-decision policy to the existing Applied AI Security Triage workflow, which already has evidence-bounded investigation, abstention, a recoverable experiment queue and model-input integrity checks.

## What it does

Defensive, executable AI-security analysis for an evidence-bounded LLM security-triage workflow in Python: a validated threat register (6 threats, 8 failure modes, 9 mitigations) with five deterministic probes on the real investigation code, a computed three-policy abstention comparison on 24 synthetic held-out cases, an ordered allow/refuse/abstain policy for structured agent requests, and an evidence-graded mitigation taxonomy. Checkers keep documents, JSON and code consistent. The latest worker run passed 94 unittest cases, the offline wheel build and the taxonomy check. Scope is synthetic and rule-based, with no language-model measurement or cyber-capable-model harm modelling.

1) Record six threats (T1-T6), eight failure modes (F1-F8) and nine typed mitigations (M1-M9: prevent, fail_closed, detect) for the prompt-injection and evidence-boundary surface of the triage workflow, and fail when a cited symbol, test or result file is missing, unknown or unused. 2) Run deterministic probes against the real investigation code. 3) Compare three abstention policies on the 24 held-out synthetic cases, counting unsupported answers, over-abstentions and wrong answers separately. 4) Define ordered rules P1-P8 that decide allow, refuse or abstain for structured agent requests, kept separate from the evidence-contract abstention. 5) Grade each mitigation as implemented, tested_in_software or measured, and reject any number attached to an unmeasured control. 6) Keep documents, JSON and code in agreement through checkers, without adding performance claims or changing earlier results.

## Solution and technologies

Four standard-library Python modules sit on top of the existing triage, dataset and identity code and import none of them in modified form. portfolio/threat_model.py holds the closed registers (FAILURE_MODES, MITIGATIONS, THREATS, SCOPE_LIMITS), validate_register and five probes (hostile_note, plan_escape, scope_leakage, unsupported_negative, evidence_aliasing) that call prepare_observation, investigate and the planners; a crashing probe counts as failed, and plan_escape includes a valid-plan positive control. portfolio/policy_memo.py computes the three-policy abstention profile and checks docs/POLICY_MEMO.md against the register and the computed numbers. portfolio/request_policy.py implements rules P1-P8 (the free-text note is never read), pushes non-allowed requests through the unchanged executor, and compares four policies over eight request variants per held-out case (192 requests). portfolio/mitigation_taxonomy.py checks docs/policy/mitigation_taxonomy.json (M1-M10) and its Markdown rendering: it resolves symbols and tests, confines cited paths to the repository root (rejecting absolute paths, '..' segments and escaping symlinks), requires a verbatim excerpt from a result file for the measured grade, and detects drift between JSON, Markdown and register. Each module has a check command that prints a JSON report followed by ok or failed. Inherited, unmodified parts of the repository (SQLite job queue, PyTorch/Transformers/PEFT adaptation, SHA-256 model-input identity, artifact replay) are not imported directly by the new modules.

Python · unittest · JSON

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
.venv/bin/python -m portfolio.mitigation_taxonomy check
```

## Results

Verified on the worker host: the five-module unittest run passed (Ran 94 tests in 0.639s, OK), the wheel build succeeded, and `python -m portfolio.mitigation_taxonomy check` printed grade counts of 0 implemented, 8 tested_in_software and 2 measured, with no taxonomy problems, then `ok`. These show that the code, tests and documents are consistent; they are not performance or model-quality measurements.

Computed rule comparisons (deterministic, no model, synthetic data with templates shared across splits): the abstention-policy profile on the 24 held-out cases (9 expect abstention) is, as cases / correct / unsupported answers / over-abstentions / wrong: evidence-contract abstention 24/24/0/0/0; ignoring unmet preconditions 24/21/3/0/0 (the three are the incomplete-collection cases); always abstaining 24/9/0/15/0. The four-policy request comparison over 192 synthetic request variants is computed by `python -m portfolio.request_policy profile` and checked against the proposal's table; its counts are not reproduced here and were not observed in this validation. Its labels follow from the same rule design, so it shows conformance of the code to the table, not that the rules are right.

Two controls (M3, M4) are graded measured. They rest on one retained, unrepeated result: a seeded linear reference policy (rank-2 update, not an LLM or pretrained model), single seed, synthetic data with 32 train, 16 validation and 24 held-out cases, selected step 96 of 96. On the 24 held-out cases the adapted and the rule policies each reached 24/24 grounded-correct outcomes and 9/9 correct abstentions, so adaptation only tied the rule control; the untrained base reached 6/24 with 18 rejected plans. This was not re-measured here and says nothing about pretrained or LoRA models or unseen attacks. The earlier repository experiments keep their own reports in HISTORY.md and are not summarized in this card.

## Scope and limitations

The threat model covers prompt-injection and evidence-boundary failures of one synthetic triage workflow. It is not a model of harm from cyber-capable models, and the taxonomy is not a taxonomy of dangerous AI capabilities.

The request policy decides allow, refuse or abstain for structured agent requests only. There is no harmful-prompt corpus, reviewer agreement or language-model measurement, and it is not a refusal policy for natural-language prompts.

All data are synthetic with templates shared across splits. The probes are deterministic fixtures, not a prompt-injection benchmark, and show no general injection resistance or isolation of arbitrary Python plugins.

Only M3 and M4 are graded measured, and both rest on one retained single-seed reference-linear-policy table that was not re-measured. It does not describe pretrained or LoRA language models. The adapted policy only tied the rule baseline.

Two of five probes (hostile_note, evidence_aliasing) have no control-removal test, and T6 (model-input drift) has no probe; it relies on the existing identity tests.

The standalone check commands of threat_model, policy_memo and request_policy, and the request_policy profile output, were not run in this validation. Only mitigation_taxonomy check has a standalone run. The combined 216-test suite was not re-run, and a full pretrained-security research experiment remains unrun.

Hashes and artifact replay detect inconsistency; they do not authenticate historical inference and are not signatures or locks. The collection-completeness flag that drives abstention is caller-asserted.

The written memo, proposal and recommendations are unpublished and not externally reviewed. No publication, interviews or coding, ongoing policy tracking, or professional analyst or cyber experience is evidenced.

The environment reused system packages (system-site-packages) with CPU PyTorch. A clean-machine installation, GPU, edge, power or Windows measurements are not established. The wheel build needs setuptools already installed.

Leftover tmp* scratch directories and *.verified-* snapshot files from earlier runs remain in the tree. Some snapshots carry superseded test counts (211/87); the root README.md, CODE_MAP.md and docs/application-d3322158.md are authoritative.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
