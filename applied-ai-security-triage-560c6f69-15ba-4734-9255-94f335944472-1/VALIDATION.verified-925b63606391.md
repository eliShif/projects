# Reproducible validation

Verified at 2026-11-28T19:13:44.849Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","-v"]}`

Exit code: 0

Output SHA-256: `8899910abf28c101469db486303d06b1151743be471507462a7ef5bad192aeef`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `a5eb9544321ce03b578cd554ff39886ee22f3bd921cad2b762d4210c60cd7b5f`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.policy_memo","check"]}`

Exit code: 0

Output SHA-256: `2c4afe9c08e0e9229e9ba5949bc54fa33d4795b0861c96387f856adeae1efe13`

Raw execution output remains in private application storage.
