# Reproducible validation

Verified at 2026-11-30T19:17:32.866Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `e856ad73f8a71ec018b327efe62cceab78ac8e3763bd115dadd4c1e22c6aa645`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `1c12650e501e12401b49292ef2b5ff832acc4e5ff495c00221e23707a673e00f`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.request_policy","check"]}`

Exit code: 0

Output SHA-256: `c59cba6901d98a05c6ef5fbccc3b3c7b96d5ad7f4d25b8dff96ac6021745e7f9`

Raw execution output remains in private application storage.
