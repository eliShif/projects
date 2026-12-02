# Reproducible validation

Verified at 2026-11-30T20:01:35.237Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy","-v"]}`

Exit code: 0

Output SHA-256: `9e38e3a676cd803dfef36fd73aa9c83ad1794a82a6db8f6404cea7c8719406c1`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `da220917eb487cd31681a34059f1ffab42b56a7d7d94de5094ac3354176be451`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
