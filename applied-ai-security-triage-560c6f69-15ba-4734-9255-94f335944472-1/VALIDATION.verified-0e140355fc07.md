# Reproducible validation

Verified at 2026-11-28T18:09:35.185Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `df13a36a92b10e20a50c463eaf5a1d9e47439d311ab57e335af2445999e96252`

## build

Command: `{"executable":".venv/bin/python","args":["-m","compileall","-q","portfolio","tests_security"]}`

Exit code: 0

Output SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.policy_memo","check"]}`

Exit code: 0

Output SHA-256: `2c4afe9c08e0e9229e9ba5949bc54fa33d4795b0861c96387f856adeae1efe13`

Raw execution output remains in private application storage.
