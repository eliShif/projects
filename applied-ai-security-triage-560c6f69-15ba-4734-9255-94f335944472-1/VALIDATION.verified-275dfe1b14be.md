# Reproducible validation

Verified at 2026-12-01T14:43:08.034Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_preservation","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `a2646345fddd39ca19e422f635dee453132345a4efc3d2ef91b624aceca8a461`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `09ffbcaefb8af64a2a2d745f4e6bf91ab8baf4254b865a4fed8952c0f5bd0919`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
