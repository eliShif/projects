# Technical documentation

This is the entry point for the current project version. Software validation and research measurements have separate scopes; a passed test is not a measured model-quality improvement.

## Guides

- [CODE_MAP.md](CODE_MAP.md)
- [EXERCISES.md](EXERCISES.md)
- [UPSTREAM.md](UPSTREAM.md)

## Current validation and revised technical records

- [Validation](docs/validation.verified-caa87f5df67b.verified-53af02ec2d3d.verified-01eb59e00e90.md)
- [docs/coverage.md](docs/coverage.verified-e0b29a65529a.verified-eb319bb4e93f.verified-572edc0a504c.verified-6189e3ede380.verified-38cb251a2bed.verified-bbfe3cea5f1e.verified-4e1bef13c95a.verified-2766e7764ba1.md)
- [docs/model-input-layouts.md](docs/model-input-layouts.verified-161f084d4d58.verified-aa197a1dfeb9.verified-fb95b96e2245.verified-6b6a9a9dcad3.md)
- [docs/operations.md](docs/operations.verified-e3c443ea8c3d.verified-7f3437750462.md)
- [docs/model-identity.md](docs/model-identity.verified-b82ad070789c.md)
- [docs/security-whitepaper.md](docs/security-whitepaper.verified-1bfb5a839d56.verified-15187ad48f78.md)

## Research evidence and history

[Earlier measurements, supporting reports and validation history](HISTORY.md) remain available with their original scope and dates. Retained historical outcomes were not necessarily rerun by the current software validation.

## Additions in this extension

- [Validation](VALIDATION.verified-743e34677c3f.md)

## Extension documents

- [docs/POLICY_MEMO.md](docs/POLICY_MEMO.md): policy memo, checked by `python -m portfolio.policy_memo check`.
- [docs/application-d3322158.md](docs/application-d3322158.md): threat register, taxonomy and requirement mapping. `python -m portfolio.threat_model check` validates the register and runs the probes; it does not check this note. The note is checked by `test_research_note_covers_register_and_states_limits` in `tests_security/test_threat_model.py`.
- [docs/policy/REFUSAL_POLICY_PROPOSAL.md](docs/policy/REFUSAL_POLICY_PROPOSAL.md): bounded allow/refuse/abstain proposal for structured agent requests, checked by `python -m portfolio.request_policy check`.
- [docs/policy/MITIGATION_TAXONOMY.md](docs/policy/MITIGATION_TAXONOMY.md) and [docs/policy/mitigation_taxonomy.json](docs/policy/mitigation_taxonomy.json): evidence-graded mitigation taxonomy, checked by `python -m portfolio.mitigation_taxonomy check`.
- [docs/policy/MITIGATION_RECOMMENDATIONS.md](docs/policy/MITIGATION_RECOMMENDATIONS.md): recommendations with evidence and limits; cited files and symbols are checked by `tests_security/test_mitigation_taxonomy.py`.

## Document versions

This file is the current technical entry point. Files named `DOCUMENTATION.verified-*.md` are generated snapshots of earlier states and are retained only for traceability; none of them is a separate current version.

## Current version

The current version of this document is [DOCUMENTATION.verified-09af74462862.md](DOCUMENTATION.verified-09af74462862.md).

Clarification: the link above is a generated pointer to a traceability snapshot. If the snapshot and this file differ, this repository-root `DOCUMENTATION.md` is authoritative.

## Current version

The current version of this document is [DOCUMENTATION.verified-a8fd43261aff.md](DOCUMENTATION.verified-a8fd43261aff.md).

### Note on generated pointers

Every "Current version" heading in this file, including the ones after this note, is a generated pointer to a different traceability snapshot. None of them designates a separate current version. Where a snapshot and this repository-root `DOCUMENTATION.md` differ, this file applies.

## Current version

The current version of this document is [DOCUMENTATION.verified-2a1605f38769.md](DOCUMENTATION.verified-2a1605f38769.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-274a97ead969.md](DOCUMENTATION.verified-274a97ead969.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-36481552a389.md](DOCUMENTATION.verified-36481552a389.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-b13db3d53317.md](DOCUMENTATION.verified-b13db3d53317.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-7d2be640e0c3.md](DOCUMENTATION.verified-7d2be640e0c3.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-df607b725393.md](DOCUMENTATION.verified-df607b725393.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-2df0709b9c20.md](DOCUMENTATION.verified-2df0709b9c20.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-f5663711c38f.md](DOCUMENTATION.verified-f5663711c38f.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-cd9533973c2a.md](DOCUMENTATION.verified-cd9533973c2a.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-0efa8fbc0c21.md](DOCUMENTATION.verified-0efa8fbc0c21.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-5c03a1438504.md](DOCUMENTATION.verified-5c03a1438504.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-2b21fc81a24e.md](DOCUMENTATION.verified-2b21fc81a24e.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-e4e51615c567.md](DOCUMENTATION.verified-e4e51615c567.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-b65abfc74d2c.md](DOCUMENTATION.verified-b65abfc74d2c.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-5a50ac0fe821.md](DOCUMENTATION.verified-5a50ac0fe821.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-cddcf107b646.md](DOCUMENTATION.verified-cddcf107b646.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-109aa1982a89.md](DOCUMENTATION.verified-109aa1982a89.md).

## Current version

The current version of this document is [DOCUMENTATION.verified-c0d198e52e51.md](DOCUMENTATION.verified-c0d198e52e51.md).
