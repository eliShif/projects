# Reproducible validation

Verified at 2026-11-30T19:47:05.606Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","-v"]}`

Exit code: 0

Output SHA-256: `fe456d2a8b69d8a4b954bcf89bc5e9ce5fdfa0ec0f1e9996f345a69d9b8e9e97`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `1befa03d94bb555759aab2ac02bd6dd239e08361c73725f67f8ae7b3fc85d895`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
