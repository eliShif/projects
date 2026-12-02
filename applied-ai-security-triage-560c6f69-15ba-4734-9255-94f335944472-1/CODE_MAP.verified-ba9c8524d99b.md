# Code map

> **Superseded snapshot, figures corrected.** This file is a retained earlier state of a document from this extension and is not a validation record. Test counts, durations and run lists in its body describe earlier states and are superseded; this includes 211 or 92 tests for the saved combined command and 87 tests or four modules for the focused run. The saved baseline output of `.venv/bin/python scripts/test_model_identity.py` reads 216 tests and OK. The current manifest records one focused five-module run (`tests_security.test_preservation`, `test_threat_model`, `test_policy_memo`, `test_request_policy`, `test_mitigation_taxonomy`; 94 tests, exit 0), the wheel build and `python -m portfolio.mitigation_taxonomy check`. No standalone run of the `threat_model`, `policy_memo` or `request_policy` check command is recorded, and any statement below that says otherwise is unsupported. Current statements are in README.md and docs/application-d3322158.md.

## Execution-time model identity extension

| Boundary | Implementation | Verification |
|---|---|---|
| Capture and verify | [model_identity.py](portfolio/model_identity.py) inventories explicit model inputs, validates shard references and compares fresh SHA-256 values with the original map. | [IdentityInventoryTests](tests_security/test_model_identity.py): unchanged inputs, same-size/same-mtime mutations, missing/added files, shards, invalid indexes and symlinks. |
| Local layout compatibility | [model_identity.py](portfolio/model_identity.py) preserves logical protocol keys, supports directory aliases and trusted shared-cache links in guarded loading, and retains an explicit closed-bundle helper policy. | [Inventory layout tests](tests_security/test_model_layouts.py), [real linked-checkpoint tests](tests_ml_identity/test_checkpoint_layouts.py), [compatibility regressions](tests_security/test_standard_checkpoint_compatibility.py) and [real compatibility tests](tests_ml_identity/test_real_standard_checkpoint_compatibility.py): supported links, shards, changed targets, queued loading and restoration. |
| Versioned tokenizer inputs | `model_files` in [model_identity.py](portfolio/model_identity.py) parses `fast_tokenizer_files` and binds all present advertised versions. | [Version inventory tests](tests_security/test_model_layouts.py) and [actual Transformers selection/mutation tests](tests_ml_identity/test_checkpoint_layouts.py), including queue delays, each evaluation arm, retries and tokenizer-to-model changes. |
| Versioned configurations and standard checkpoints | [model_identity.py](portfolio/model_identity.py) binds advertised configuration inputs, supports dot-relative shards, ignores unused monolithic indexes and preserves distinct symlink/parent shard identities. | [Compatibility regressions](tests_security/test_standard_checkpoint_compatibility.py) and [actual configuration selection/loading tests](tests_ml_identity/test_real_standard_checkpoint_compatibility.py), including mutation rejection at affected boundaries. |
| Frozen queue protocol | [security_pipeline.py](portfolio/security_pipeline.py) captures once, validates saved identities on resume and passes them to every training/evaluation call. | [QueuedIdentityTests](tests_security/test_model_identity.py): delay, two evaluation boundaries, retry, reopen, expired leases and unpublished failures. |
| Training and policy loading | [security_models.py](portfolio/security_models.py) verifies before optional imports/loading and preserves the separate adapter-receipt path. | [Queue regressions](tests_security/test_model_identity.py) and [real tensor integration](tests_ml_identity/test_pretrained_identity.py). All eight original real identity tests also passed within the latest 124-test worker run. |
| Actual library calls | [local_lm.py](portfolio/local_lm.py) checks immediately before tokenizer and model `from_pretrained` when given expected identities. | [LoaderBoundaryTests](tests_security/test_model_identity.py) uses explicit loader doubles. The [real identity tests](tests_ml_identity/test_pretrained_identity.py) and [layout tests](tests_ml_identity/test_checkpoint_layouts.py) passed unchanged-input controls and tokenizer-to-model mutation rejection in the latest 124-test combined worker run. |
| Preservation | [check_preservation.py](scripts/check_preservation.py) checks the normalized 141-entry authoritative inventory against an explicit change allowlist; private worker output and generated packaging files are excluded. The earlier 148/143 totals describe the 1 November 2026 pre-publication workspace. | [test_preservation.py](tests_security/test_preservation.py) checks deletion/replacement; [packaging regressions](tests_security/test_preservation_packaging.py) allow regenerated/missing build output while rejecting source, test and result changes. |
| Repair checkpoint preservation | [check_layout_preservation.py](scripts/check_layout_preservation.py) checks the 235-file recovery checkpoint using the current nine-file allowlist. The ephemeral project-root CPU pip constraint is excluded from source preservation; historical tests and results remain protected. | [Repair preservation tests](tests_security/test_layout_preservation.py) and [compatibility preservation regressions](tests_security/test_standard_checkpoint_compatibility.py) check protected changes and the narrowly scoped host-constraint exclusion. The five-edit count belongs to the earlier 1 November 2026 layout repair. |
| Combined regression command | [test_model_identity.py](scripts/test_model_identity.py) runs the security and both tensor suites, including real tiny local checkpoints. | Uses the original tests plus the added identity/preservation tests; missing dependencies fail explicitly. |

The security call chain is `Pipeline.work_once → train_pretrained →
PretrainedPolicy → LocalLM` for fitting, and two independent `PretrainedPolicy →
LocalLM` chains for evaluation. Both chains receive the same original identity
map. Rehashing at work time never updates the protocol. Model-identity failure
uses the existing attempt failure record and bounded queue retry mechanism.

The generic inherited LocalLM API remains usable without an identity map; the
security queue always supplies one. The checks do not lock files across library
reads. See [current scope, evidence and limitations](docs/model-input-layouts.md).

## Retained investigation and experiment components

The default path is `security_pipeline.run → JobStore → prepare → train → evaluate`.
`security_smoke` exercises the same path in a temporary workspace and exits.

| Component | Implementation | Behavior and verification |
|---|---|---|
| Alert and event boundary | [security_triage.py](portfolio/security_triage.py), [telemetry.py](portfolio/telemetry.py) | Validates identity, time, completeness, event schema and budget; exact actor/time retrieval. [Triage tests](tests_security/test_triage.py). |
| Versioned policy execution | [evidence_agent.py](portfolio/evidence_agent.py), `policy_values` in [security_triage.py](portfolio/security_triage.py) | Existing typed lookups resolve latest policy or abstain on missing/conflicting facts. [Inherited evidence tests](tests/test_evidence_agent.py), [triage tests](tests_security/test_triage.py). |
| Bounded planner/executor | [security_triage.py](portfolio/security_triage.py) | Rule, JSON-model and learned planners choose among two investigations and abstention. Scope and semantic checks precede execution. Findings and citations are constructed from evidence. No response tools. [Triage tests](tests_security/test_triage.py). |
| Evidence and JSON boundaries | [security_triage.py](portfolio/security_triage.py), [common.py](portfolio/common.py), [reliable_service.py](portfolio/reliable_service.py) | Separate planner/executor snapshots; duplicate keys, nonfinite numbers, nesting and incomplete bodies rejected. [Triage tests](tests_security/test_triage.py), [boundary tests](tests_security/test_acceptance.py), [HTTP tests](tests_security/test_http_contract.py). |
| Data preparation | [security_data.py](portfolio/security_data.py) | 32 train, 16 validation and 24 test cases; disjoint actors/events; independent label checks. [Data tests](tests_security/test_triage.py). |
| Reference adaptation | [security_models.py](portfolio/security_models.py) | Real analytic gradients train a rank-2 update of a frozen seeded linear policy. This backend is not an LLM. [Gradient and checkpoint tests](tests_security/test_models.py). |
| Pretrained adaptation | [security_models.py](portfolio/security_models.py), [adapter_tuning.py](portfolio/adapter_tuning.py), [local_lm.py](portfolio/local_lm.py) | Local safetensors, masked answer-token loss, frozen base, query/value LoRA, validation selection and candidate NLL inference. Both [inherited tensor tests](tests_ml/test_security_torch.py) now pass using a random tiny fixture. Historical missing-dependency failures remain recorded; no full pretrained-security research run has been added. |
| Evaluation and writing | [security_eval.py](portfolio/security_eval.py) | Identical observations across arms, raw outputs and failed calls, citation-aware scoring, family counts, paired changes, report generation and replay of successful and rejected plans. [Evaluation tests](tests_security/test_pipeline.py). |
| Durable lifecycle | [security_pipeline.py](portfolio/security_pipeline.py), [reliable_service.py](portfolio/reliable_service.py) | Idempotent stages, prerequisite receipts, renewable leases, bounded retries and attempt-specific artifacts. Only fenced completion publishes a receipt. [Pipeline and queue tests](tests_security/test_pipeline.py). |
| HTTP contract | [reliable_service.py](portfolio/reliable_service.py) | Structured `security_triage` payloads, authorization, body limits and ambiguous-length rejection. Training stages are internal and rejected by the HTTP validator. [Byte-stream handler tests](tests_security/test_http_contract.py); [socket tests](tests/test_service.py) need socket access. |
| Combined service acceptance | [security_acceptance.py](portfolio/security_acceptance.py) | 32 jobs, four workers, duplicate HTTP submissions, invalid requests, database reopen, expired-lease recovery, stale-write rejection and five adversarial plan fixtures. Saves raw outcomes and checks them during audit. [Acceptance tests](tests_security/test_acceptance.py). |
| Finite smoke | [security_smoke.py](portfolio/security_smoke.py) | Runs all stages, verifies resume/replay, submits a hostile-note alert and rejects stale completion. |

`protocol.json` records source/data/model digests and budgets before processing.
`manifest.json` references completed stage receipts. Each receipt names files in
an attempt directory and their hashes; `audit` checks these and replays findings
and scores. The database is needed for resuming work, but saved receipts and
artifacts suffice for offline audit. Hashes are integrity checks, not signatures.
Format-2 runs also retain `acceptance.json` and verify that the research report
matches the recorded metrics. Format-1 checkpoint artifacts remain auditable.

The inherited vision, language-model efficiency, telemetry and Qwen experiments
remain in their original modules and result directories. Their methodology and
negative results are retained in `docs/` and linked from the root README.

## Additions in this extension

The four extensions below (threat model, policy memo, request policy, evidence-graded
taxonomy) add modules and tests only; no existing module, test or result was modified.
Test counts in the identity rows above (including the word "latest" in them) refer to the
earlier 124-test worker run they name, not to the current state. The combined command
`scripts/test_model_identity.py` discovers all four added test families. The baseline output
supplied for that saved command in the four-extension state reports 211 tests and `OK`
(timings vary between runs and hosts and are not quoted). That 211-test figure is the recorded output of the command itself, not a separate
earlier review run, and it was not re-run while editing these documents. See "Test-count wording" below
for what the current worker manifest records.

## Threat model and taxonomy extension

| Component | Implementation | Behavior and verification |
|---|---|---|
| Register data | `FAILURE_MODES`, `MITIGATIONS`, `THREATS`, `SCOPE_LIMITS` in [threat_model.py](portfolio/threat_model.py) | Closed taxonomy (F1-F8, M1-M9 with prevent/fail_closed/detect kinds) and threats T1-T6 citing existing symbols and tests. |
| Consistency check | `validate_register` | Verifies that every cited implementation symbol, test method and result file exists, codes resolve, nothing is unused and residual-risk text is present. [RegisterTests](tests_security/test_threat_model.py) include broken-reference and empty-root failures. |
| Executable probes | `probe_*` functions and `run_probes` | Run `prepare_observation`, `investigate` and the planners from [security_triage.py](portfolio/security_triage.py) on crafted inputs derived from [security_data.py](portfolio/security_data.py). A crashing probe counts as failed. [ProbeTests](tests_security/test_threat_model.py) check that all five probes pass on the current code and mutation-test three of them: `plan_escape` (plan validator disabled, JSON parsing made lenient), `scope_leakage` (unscoped retrieval) and `unsupported_negative` (abstention removed). `hostile_note` and `evidence_aliasing` have no control-removal test, and T6 (M8, M9) has no probe. |
| Command line | `main` (`check`, `render`) | `check` exits 1 on any register problem or failed probe. Covered by `CommandAndNoteTests`. |
| Research note | [docs/application-d3322158.md](docs/application-d3322158.md) | Written narrative; a test requires every register identifier, scope limit and abstention reason to appear in it. |

The probes only call existing read-only functions. No existing module, test or
result was modified. The extension is bounded to prompt-injection and
evidence-boundary failures of this workflow.

## Policy memo and abstention-policy comparison

| Component | Implementation | Behavior and verification |
|---|---|---|
| Memo | [POLICY_MEMO.md](docs/POLICY_MEMO.md) | Scope, threat and control tables, abstention analogy, qualitative case comparison, recommendations, literature pointer and limits. |
| Policy comparison | `abstention_profile`, `score` and the three policy functions in [policy_memo.py](portfolio/policy_memo.py) | Runs `prepare_observation`, `investigate` and `RulePlanner` from [security_triage.py](portfolio/security_triage.py) over the held-out split from [security_data.py](portfolio/security_data.py). Counts correct, unsupported-answer, over-abstention and wrong decisions. [ProfileTests](tests_security/test_policy_memo.py) include a patched-control failure case. |
| Memo checker | `check_memo` in [policy_memo.py](portfolio/policy_memo.py) | Verifies required sections, cited paths and symbols (fenced blocks ignored), threat and control tables against `THREATS` and `MITIGATIONS` in [threat_model.py](portfolio/threat_model.py), scope-limit statements and the numeric profile rows. [MemoConsistencyTests](tests_security/test_policy_memo.py) mutate the memo to confirm each defect is reported. |
| Command line | `main` (`check`, `profile`) | `check` exits 1 for a missing or inconsistent memo or register; covered by `CommandTests`. |

The module imports the existing register and triage code and changes none of it.
The comparison is an analogy for refusal trade-offs on synthetic cases, not a
refusal policy and not a language-model measurement.

## Extension verification map

This section restates the extension rows above as one table with a header, mapping
each requirement to its implementation and tests. Requirement identifiers in this table
follow the first extension brief (see "Requirement identifiers" below).

| Requirement | Implementation | Tests |
|---|---|---|
| R07 threat modelling, scoped to prompt injection against this workflow | `THREATS`, `FAILURE_MODES`, `run_probes` in [threat_model.py](portfolio/threat_model.py) | `RegisterTests`, `ProbeTests` in [test_threat_model.py](tests_security/test_threat_model.py) |
| R08 mitigation taxonomy (prevent, fail_closed, detect) | `MITIGATIONS`, `validate_register` in [threat_model.py](portfolio/threat_model.py) | `RegisterTests`, including broken-reference and empty-root failures |
| R09 abstention policy as an analogy, not a refusal policy | `abstention_profile`, `score` in [policy_memo.py](portfolio/policy_memo.py) | `ProfileTests` in [test_policy_memo.py](tests_security/test_policy_memo.py) |
| R02, R03a, R11 written, evidence-cited memo | [POLICY_MEMO.md](docs/POLICY_MEMO.md), `check_memo` in [policy_memo.py](portfolio/policy_memo.py) | `MemoConsistencyTests` |
| R10 literature pointer, motivation only | "Literature pointers" section of [POLICY_MEMO.md](docs/POLICY_MEMO.md) | `MemoConsistencyTests` (path checks) |
| Command lines | `main` in both modules | `CommandAndNoteTests`, `CommandTests` |

Test-count wording. The 124-test statements in the identity rows above describe that
earlier run and are not the current result. The combined command's result for the
four-extension state is the supplied baseline output (211 tests, `OK`; timing not quoted)
mentioned above. Figures of 164 tests and its timing belong to an earlier state with
only two of the four extensions; they are historical, not backed by this validation,
and should not be relied on. The current worker manifest records exactly three runs: one
focused run of four test modules (`test_request_policy`, `test_mitigation_taxonomy`,
`test_threat_model`, `test_policy_memo`) with 87 tests and exit 0 in an earlier validation (the latest validation also includes `test_preservation`: 94 tests, exit 0), the wheel build with
exit 0, and `python -m portfolio.mitigation_taxonomy check` (the smoke command) with exit 0.
The numbers 40 and 164 are not observed runs of the current state. The `check` commands of
`threat_model`, `policy_memo` and `request_policy` were exercised only through unit tests
that call `main`, not as separate command-line runs in the manifest; `mitigation_taxonomy
check` is the one standalone command-line run. Timings differ between hosts.

Requirement identifiers. The two verification-map tables use the identifiers of different
extension briefs, so the same label can name different capabilities. In the table above
(first brief) R07 is threat modelling, R08 the mitigation taxonomy and R09 the abstention
analogy. In the last table of this file (second brief) R07 is the evidence-graded taxonomy
and R08 the bounded request-policy proposal. The mapping in
[docs/application-d3322158.md](docs/application-d3322158.md) states which identifiers it
uses per section.

Three of five probes have control-removal tests (`plan_escape`, `scope_leakage`,
`unsupported_negative`). `hostile_note` and `evidence_aliasing` do not, and T6
(model-input drift) has no probe and relies on the existing identity tests.

## Request decision policy and evidence-graded taxonomy

| Component | Implementation | Behavior and verification |
|---|---|---|
| Decision rules | `RULES`, `decide` in [request_policy.py](portfolio/request_policy.py) | Ordered rules P1-P8 return allow, refuse or abstain from the request fields and the prepared observation (alert ID, anchor, policy, blocked reason). The alert note is not read. [DecisionTests](tests_security/test_request_policy.py) reach every rule and compare decisions with a hostile and a benign note. |
| Defence in depth | `run_through_executor`, `handle` | Feed a request to the unchanged `investigate` of [security_triage.py](portfolio/security_triage.py). Tests require that a non-allowed request yields no citations and no response actions, and that an allowed request completes with the dataset's expected disposition. |
| Request variants | `build_requests`, `expected_decision` | Eight variants per dataset case from [security_data.py](portfolio/security_data.py); the expected decision uses the oracle label and the variant only. |
| Policy comparison | `request_profile`, `score` | Counts correct, harmful-allowed, unsupported-allowed, over-refused, over-abstained and misrouted decisions for four policies. [ProfileTests](tests_security/test_request_policy.py) patch out the evidence precondition and the scope rule and require the counts to change. |
| Proposal checker | `check_proposal`, `main` (`check`, `profile`) | Verifies sections, cited paths and symbols, the rule table against `RULES`, scope-limit statements and the numeric table. [ProposalTests](tests_security/test_request_policy.py) mutate the document to confirm each defect is reported. |
| Graded taxonomy | [mitigation_taxonomy.json](docs/policy/mitigation_taxonomy.json), `check_taxonomy` in [mitigation_taxonomy.py](portfolio/mitigation_taxonomy.py) | Compares each entry with `MITIGATIONS` in [threat_model.py](portfolio/threat_model.py), resolves implementation and test symbols, requires a verbatim excerpt from a result file for the measured grade and rejects numbers on unmeasured entries. [TaxonomyDataTests](tests_security/test_mitigation_taxonomy.py) cover each rejection. |
| Taxonomy document | `check_document`, `render_markdown` | The table in [MITIGATION_TAXONOMY.md](docs/policy/MITIGATION_TAXONOMY.md) must carry the same kind and grade as the JSON. [DocumentTests](tests_security/test_mitigation_taxonomy.py). |
| Written documents | [REFUSAL_POLICY_PROPOSAL.md](docs/policy/REFUSAL_POLICY_PROPOSAL.md), [MITIGATION_RECOMMENDATIONS.md](docs/policy/MITIGATION_RECOMMENDATIONS.md) | Proposal with rules, examples, comparison, open questions and limits; short recommendations summary. Cited files and symbols are tested to exist. |

The new modules import the existing register, triage and dataset code and change none of
it. The scope is structured requests to one agent and one workflow; it is not a refusal
policy for language-model prompts and not a taxonomy of dangerous capabilities.

Requirement map for the request-policy and graded-taxonomy extension (identifiers follow
the second brief, which differs from the first map above):

| Requirement | Implementation | Tests |
|---|---|---|
| R08 refusal-policy proposal, bounded to agent requests | `decide`, `request_profile` in [request_policy.py](portfolio/request_policy.py) | `DecisionTests`, `ProfileTests` |
| R07 evidence-graded taxonomy | `check_taxonomy` in [mitigation_taxonomy.py](portfolio/mitigation_taxonomy.py) | `TaxonomyDataTests`, `DocumentTests` |
| R02, R10 written proposal and recommendations | [docs/policy](docs/policy/REFUSAL_POLICY_PROPOSAL.md) documents, `check_proposal` | `ProposalTests`, `DocumentTests` |
| R06 request surface mapped to the register | `decide` with `THREATS` in [threat_model.py](portfolio/threat_model.py) | `DecisionTests` |
