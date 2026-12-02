# Reproducible validation

Verified at 2026-11-30T19:04:12.607Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `b22752752200e644d49bb6c7bb38df73a8f09d70af6311ceb6fb47199849f0c1`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `f860e48cd7dd16203f2bc410f8c992de51176efde2549aa688613038c19f9427`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.request_policy","check"]}`

Exit code: 0

Output SHA-256: `c59cba6901d98a05c6ef5fbccc3b3c7b96d5ad7f4d25b8dff96ac6021745e7f9`

Raw execution output remains in private application storage.
