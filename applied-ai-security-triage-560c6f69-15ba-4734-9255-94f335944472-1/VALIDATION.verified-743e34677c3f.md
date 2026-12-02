# Reproducible validation

Verified at 2026-11-25T17:33:59.924Z

## tests

Command: `{"executable":".venv/bin/python","args":["scripts/test_model_identity.py"]}`

Exit code: 0

Output SHA-256: `ab20e2868caf8f080b1ce03f2fa9cd165601eb5579b1c8bd5d83df5ce5cbcbf1`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `1ef8181ff28c9a694205f14cebf2036e54fd7c6701f2fe1b066bb67b2fe95760`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.threat_model","check"]}`

Exit code: 0

Output SHA-256: `a14a4cff48e628b1d32a93cb793f0e692eb8579636fbd6f24e9b202e69e77626`

Raw execution output remains in private application storage.
