# Reproducible validation

Verified at 2026-12-01T15:46:55.388Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_preservation","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `50b7b0a2be24f890389b7239263b499f23b3f216f5fe2a9e717014f839598d1b`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `ffd08724f7af87bc0c1ce7be78047da9ff188a15a6c2054a5b11ec06e8983207`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
