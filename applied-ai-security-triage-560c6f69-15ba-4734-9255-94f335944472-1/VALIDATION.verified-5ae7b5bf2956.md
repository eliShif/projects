# Reproducible validation

Verified at 2026-11-28T20:04:34.076Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `735c65fc1bf9a03aab75c544dc24b1d1869751419f87eb89dd8492802a4e3f00`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `bcdb396e76d39d4c9f0339412eb641ad4be68f2e17f8c8403e45d2323b988d0e`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.policy_memo","check"]}`

Exit code: 0

Output SHA-256: `2c4afe9c08e0e9229e9ba5949bc54fa33d4795b0861c96387f856adeae1efe13`

Raw execution output remains in private application storage.
