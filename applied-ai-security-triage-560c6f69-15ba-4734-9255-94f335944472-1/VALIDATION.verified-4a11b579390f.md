# Reproducible validation

Verified at 2026-11-30T21:17:26.639Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","-v"]}`

Exit code: 0

Output SHA-256: `5cc96dcc0e240d1cc460095ffc7e076ff655aaedbed7bd7109f0a6bb2c794053`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `b6ddc4336989c43ad26927b8454a8e3e931312217ed7848eb81ed4e956345f7c`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
