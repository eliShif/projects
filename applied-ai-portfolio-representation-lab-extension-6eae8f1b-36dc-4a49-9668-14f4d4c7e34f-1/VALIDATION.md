# Reproducible validation

Verified at 2026-12-23T23:09:41.529Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","discover","-s","tests","-v"]}`

Exit code: 0

Output SHA-256: `14d20630d77ac8adc728eb3cdd3c65c02220a2c690dd45cd11cb84b035e9d477`

## build

Command: `{"executable":".venv/bin/python","args":["-m","compileall","-q","portfolio","tests"]}`

Exit code: 0

Output SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.representation_lab","--quick","--out","/tmp/representation-lab-smoke"]}`

Exit code: 0

Output SHA-256: `a25177370b0ab15d17fca7358524bd74bdfcce03765b57b9efa9ba8ef5328b67`

Raw execution output remains in private application storage.
