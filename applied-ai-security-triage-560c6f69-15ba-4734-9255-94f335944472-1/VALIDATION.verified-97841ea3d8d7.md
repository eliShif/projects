# Reproducible validation

Verified at 2026-11-30T21:46:44.337Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","-v"]}`

Exit code: 0

Output SHA-256: `686eeffd1ef9cca83d19f296849602fff6e949ef762d6cccbecaea5a06c09e0f`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `15be0d656f9ccf31b1395b3d025b8ec4d07c2c4b1c4bd3334d1e21f98aaeeda9`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
