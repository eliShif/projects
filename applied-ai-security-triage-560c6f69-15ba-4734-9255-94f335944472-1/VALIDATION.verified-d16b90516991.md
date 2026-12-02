# Reproducible validation

Verified at 2026-11-28T18:30:43.931Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `493945d41b873f6fe1c063f77c265d6d34e50d53396cc760da20fec55fa9506c`

## build

Command: `{"executable":".venv/bin/python","args":["-m","compileall","-q","portfolio","tests_security"]}`

Exit code: 0

Output SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.policy_memo","check"]}`

Exit code: 0

Output SHA-256: `2c4afe9c08e0e9229e9ba5949bc54fa33d4795b0861c96387f856adeae1efe13`

Raw execution output remains in private application storage.
