# Applied AI Security Triage: policy memo and abstention-policy comparison extension

LLM-assisted security triage reads untrusted text (alert notes, event strings) and produces findings. Written policy analysis of such a workflow tends to drift from the code it describes: cited files disappear, control tables go stale and quoted numbers stop matching what the code computes. It is also easy to blur two ideas: abstaining because an evidence contract is unmet, and refusing a request. This extension asks how to write a short policy and evaluation-design memo whose threat model, control taxonomy and numbers are checked against the repository, and how to compare abstention policies while counting unsupported answers and over-abstentions separately.

## What it does

Additive Python extension to an LLM security-triage project. It provides a bounded policy and evaluation-design memo, a checker that verifies the memo's cited files and symbols, its threat and control tables, and its numbers against the repository, and a three-policy abstention comparison on 24 held-out synthetic cases. That comparison counts unsupported answers and over-abstentions separately and is explicitly an analogy to refusal trade-offs, not a refusal policy. The worker run passed the 164-test combined suite, the wheel build and the memo consistency check on CPU. The evidence is synthetic, deterministic and unreviewed.

1) Write a bounded policy memo (docs/POLICY_MEMO.md) covering the threat model, a mitigation taxonomy (prevent, fail_closed, detect), a qualitative case comparison, six recommendations that each state what their evidence does not support, a literature pointer and explicit limits. 2) Build an executable checker (portfolio/policy_memo.py) that fails when a cited file or symbol is missing, when the memo's threat or control tables disagree with the register in portfolio/threat_model.py, or when a memo number differs from a computed result. 3) Compare three abstention policies on the 24 held-out synthetic triage cases, with unsupported answers and over-abstentions reported as separate error classes, and label it an analogy to over- and under-refusal rather than a refusal policy. 4) Leave the existing threat-model register, probes, tests and results unchanged, and append documentation only.

## Solution and technologies

The extension is additive and reuses the existing triage code. portfolio/policy_memo.py imports RulePlanner, prepare_observation, investigate and execute_investigation from portfolio/security_triage.py, the held-out split from portfolio/security_data.py and the threat/mitigation register from portfolio/threat_model.py.

- abstention_profile and score run three decision policies over the 24 held-out cases: evidence-contract abstention, ignoring unmet preconditions, and always abstaining. score classifies each decision as correct, unsupported answer, over-abstention or wrong, and rejects mismatched input lengths.
- check_memo checks required sections, scope-limit statements and abstention reasons. It checks cited paths and symbols, ignoring fenced example blocks. It compares the threat and control tables with THREATS and MITIGATIONS, and compares the numeric profile rows with the computed profile. An empty or missing memo fails.
- The command line (python -m portfolio.policy_memo check|profile) prints a JSON report and ok (exit 0) or failed (exit 1).
- docs/POLICY_MEMO.md is the memo. tests_security/test_policy_memo.py holds ConsistencyTests-style mutation tests (missing section, nonexistent path or symbol, wrong control kind, drifted threat row, changed number, removed scope limit, empty memo, register drift), profile tests and command tests.
- Sections were appended to README.md, CODE_MAP.md, EXERCISES.md and docs/application-d3322158.md. The last of these maps requirements using the current identifiers and supersedes the earlier coverage-table labels.

Python · unittest

## Quick start

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip --disable-pip-version-check install 'setuptools>=77' wheel
.venv/bin/python -m pip --disable-pip-version-check install -r requirements.txt
.venv/bin/python -m pip --disable-pip-version-check install -r requirements-identity-validation.txt
.venv/bin/python -m portfolio.policy_memo check
```

## Results

Worker validation on CPU (PyTorch 2.15.0+cpu), all exit 0:

- Combined regression command (.venv/bin/python scripts/test_model_identity.py): Ran 164 tests in 178.426 s, OK. It includes the policy-memo tests, the threat-model tests and the earlier identity, pipeline, HTTP-contract and tensor suites.
- Wheel build (applied_ai_security_triage-0.1.0, 81,237 bytes) succeeded.
- Documented run (python -m portfolio.policy_memo check) printed memo_problems [], register_problems [], scope triage_abstention_analogy_only and ok. So the memo's cited paths and symbols, its tables and its numeric rows agreed with the repository and the computed profile at that run.

Abstention-policy comparison. Method: a deterministic rule planner (RulePlanner) over the 24 held-out synthetic cases, 9 of which expect abstention. Baseline: the evidence-contract policy. One synthetic dataset, no seeds or training involved, with templates shared across splits. The rows below are (cases / correct / unsupported answers / over-abstentions / wrong), as taken from the memo values in the supplied descriptions and checked by the passing consistency run:

- evidence-contract abstention: 24 / 24 / 0 / 0 / 0.
- ignoring unmet preconditions: 24 / 21 / 3 / 0 / 0. The three unsupported answers are the incomplete-collection cases.
- always abstaining: 24 / 9 / 0 / 15 / 0. It is right only on the 9 cases that expect abstention.

These counts are a descriptive comparison of decision rules on synthetic cases. They are not accuracy of a language model, not a refusal-policy evaluation and not evidence of generalization. They were produced by the checker's computation and not by a separate seeded experiment. Earlier experiments in the repository keep their own reports and negative findings, linked from HISTORY.md, and are not summarized here.

## Scope and limitations

The checker confirms consistency between the memo and the repository, not that the analysis is correct or complete.

The abstention comparison uses a deterministic rule planner on 24 held-out synthetic cases with templates shared across splits. It is not a language-model measurement, not a refusal policy, and it does not test refusal of dangerous prompts or generalization to unseen cases.

The threat model covers prompt-injection and evidence-boundary failures of this triage workflow only. It does not cover harm from cyber-capable models or a taxonomy of dangerous AI capabilities.

Qualitative method is conceptual analysis of code, tests and retained reports. There are no interviews or coding, the memo is unpublished and unreviewed externally, and the literature link is motivation only with no ongoing publication tracking.

Collection completeness is a caller assertion. Hashes and replay are integrity checks, not signatures or authentication of inference, and a concurrent writer can race a library read.

The full pretrained-security research experiment remains unrun, and tiny random-model tests show integration only. Retained earlier research results and their negative findings are unchanged and were not re-measured for this extension.

Validation ran on CPU with a system-site-packages virtual environment. No clean-machine installation, GPU, edge, power or Windows measurement exists.

Historical input: an early builder session executed nothing, and the README and CODE_MAP still cite earlier 124- and 142-test runs. The later worker run (164 tests, wheel build and policy_memo check, all exit 0) supersedes the 142-test figure; the earlier figures belong to those earlier runs.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

---

**Superseded snapshot notice.** This file is a retained earlier state of the project README. It is not an authoritative validation record. Any test count (for example 40, 124, 142 or 164 tests), run duration in seconds, or statement about which commands were run is an unverified historical quotation with no supporting artifact in the current validation record. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records three runs for the extension: the focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy` and `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build, and `python -m portfolio.mitigation_taxonomy check`, which is the only standalone `check` command with a recorded run. The `threat_model`, `policy_memo` and `request_policy` check commands are covered only by unit tests that call `main`. Current statements are in [README.md](README.md) and [docs/application-d3322158.md](docs/application-d3322158.md).
