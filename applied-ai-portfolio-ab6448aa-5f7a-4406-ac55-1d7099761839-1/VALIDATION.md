# Reproducible validation

Verified at 2026-12-08T16:08:00.442Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","discover","-s","tests","-v"]}`

Exit code: 0

Output SHA-256: `811f109cf06fb5d476a46ff95366f322ce2f05e5e8de44f30e474cb08f0378d9`

## build

Command: `{"executable":".venv/bin/python","args":["-m","compileall","-q","portfolio","tests"]}`

Exit code: 0

Output SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","portfolio.log_warehouse","--out","/tmp/log-smoke"]}`

Exit code: 0

Output SHA-256: `52781ab2b76a869ab160de6767e4ddc259c7bf4a220e51b5dfc54ad32f468d71`

Raw execution output remains in private application storage.
