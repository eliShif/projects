# Reproducible validation

Verified at 2026-11-28T19:37:01.944Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `6d8b780304639a7891c418feba8cb7bef62dac2917cf47815becc52bf014118d`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `4a55e80f3f1eff5179fdd927f3c0cf5d2184eec6f0907a9460077a9cc6ee75f3`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.policy_memo","check"]}`

Exit code: 0

Output SHA-256: `2c4afe9c08e0e9229e9ba5949bc54fa33d4795b0861c96387f856adeae1efe13`

Raw execution output remains in private application storage.
