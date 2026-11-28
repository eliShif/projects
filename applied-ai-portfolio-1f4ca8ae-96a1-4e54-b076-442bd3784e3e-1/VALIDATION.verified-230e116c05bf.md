# Reproducible validation

Verified at 2026-11-28T23:56:52.834Z

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","discover","-s","tests","-v"]}`

Exit code: 0

Output SHA-256: `3131ce749b7b2687369b3a608d8d071a83078231dfaa8c830faca940fa006bd5`

## build

Command: `{"executable":"npm","args":["--prefix","ts","run","build"]}`

Exit code: 0

Output SHA-256: `fe8e2c6c6a72de05da1a692ac2e40107c93cce437ba660f9a7ac4c02768987dc`

## documented_run

Command: `{"executable":"node","args":["ts/dist/src/cli.js","--selfcheck","--seed","17"]}`

Exit code: 0

Output SHA-256: `ee8cd9f1364b511008f6c6f393fa91f2e63af06a26e38e46dc592a2c127cdeb3`

Raw execution output remains in private application storage.
