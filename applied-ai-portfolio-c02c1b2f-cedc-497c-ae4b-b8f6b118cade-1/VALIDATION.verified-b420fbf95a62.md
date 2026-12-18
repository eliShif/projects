# Reproducible validation

Verified at 2026-12-18T15:20:25.904Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","discover","-s","tests","-v"]}`

Exit code: 0

Output SHA-256: `ba34db21d8ecedc62175466cfec4c2f42a1a78c0069d57e4af2c28e4a099a5af`

## build

Command: `{"executable":".venv/bin/python","args":["-m","compileall","-q","portfolio","tests"]}`

Exit code: 0

Output SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.pandas_analysis","--out","/tmp/pandas-smoke","--train-episodes","60","--validation-episodes","40","--test-episodes","60"]}`

Exit code: 0

Output SHA-256: `4e310dd7b465deaabbefbd86a5b23b56040afeead7424144418bfdf0b1cee1be`

Raw execution output remains in private application storage.
