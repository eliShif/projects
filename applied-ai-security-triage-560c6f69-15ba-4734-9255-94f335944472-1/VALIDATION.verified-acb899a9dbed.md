# Reproducible validation

Verified at 2026-11-30T18:36:31.915Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `6224078f16c43942bd51d7761bc7e047f08a5784141e8cd0bc88bcfedb01a7c3`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `68865bc8b48cde039e560f5371d063362c5a3c7b87911c10798b3521053eb104`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.request_policy","check"]}`

Exit code: 0

Output SHA-256: `c59cba6901d98a05c6ef5fbccc3b3c7b96d5ad7f4d25b8dff96ac6021745e7f9`

Raw execution output remains in private application storage.
