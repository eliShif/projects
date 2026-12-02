# Reproducible validation

Verified at 2026-12-01T15:17:09.390Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_preservation","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `789f4e5c6ad42500430570b9e5f0986df4838c43dea6c85a7fba80d9ee0e2ef5`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `abe126c04e4b6debdf86670c67aab9f8dc41809eb2cc9ffc2925c3fd75e7aeb6`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
