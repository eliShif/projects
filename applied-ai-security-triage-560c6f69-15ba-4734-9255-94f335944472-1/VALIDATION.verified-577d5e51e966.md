# Reproducible validation

Verified at 2026-12-02T14:24:09.957Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_preservation","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `8532be4d3dd1c3b470d50dcbffcaa0b1a757d727e3cb7ac7a28c977394e538f2`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `d732526f6ee0680ef124d889c3859296e28f6b3ece0ebf1026bf68b927fd6b15`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
