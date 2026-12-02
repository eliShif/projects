# Reproducible validation

Verified at 2026-12-01T14:57:12.583Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","tests_security.test_preservation","tests_security.test_threat_model","tests_security.test_policy_memo","tests_security.test_request_policy","tests_security.test_mitigation_taxonomy"]}`

Exit code: 0

Output SHA-256: `38fd70f076f20b044f0a191bc52e98d08a57abe2d23b8b56c5344b24e7e5f0af`

## build

Command: `{"executable":".venv/bin/python","args":["-m","pip","--isolated","--disable-pip-version-check","wheel","--no-index","--no-cache-dir","--no-build-isolation","--no-deps","--wheel-dir","dist","."]}`

Exit code: 0

Output SHA-256: `1f4bcc3f35207f42180de778bd1216dab422ccbceb4bad28ea124fc7275a4a5f`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.mitigation_taxonomy","check"]}`

Exit code: 0

Output SHA-256: `38076333cb93611a1798383cb639a9e4bf4c34a8664297893d82854880973352`

Raw execution output remains in private application storage.
