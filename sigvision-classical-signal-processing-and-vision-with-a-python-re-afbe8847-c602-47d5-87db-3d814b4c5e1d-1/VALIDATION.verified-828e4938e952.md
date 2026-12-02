# Reproducible validation

Verified at 2026-11-25T16:44:49.147Z (earlier validation. Its documented run was `sigvision.experiment --quick --require-cpp`, and the records below describe that run.)

Note: the latest validation, of the learned corner detection extension, recorded:

- tests (`.venv/bin/python -m unittest discover -s tests -v`): exit code 0, 135 tests OK, output SHA-256 `0a5751c50e027d4f03acafcdf82f88827707e214a9e105e37842bb225d5f6270`.
- build (`make build`): exit code 0, output SHA-256 `a936cfa7597342406a4c81d8c35aa290dff939bd69bff50b6eb363aa4cf3247e`.
- documented run (`.venv/bin/python -m sigvision.learned --quick`): exit code 0, output SHA-256 `022450dbabdb3c06575cc84d7f0bd4c3a3816f49a8501f327d4995942b843f74`.

PyTorch 2.15.0+cpu was installed from the CPU-only index for that validation.

## tests

Command: `{"executable":".venv/bin/python","args":["-m","unittest","discover","-s","tests","-v"]}`

Exit code: 0

Output SHA-256: `3272c18bfe201a7387ac9b8d956f1ab2c56e228f4e82c54858b740aaeece6b49`

## build

Command: `{"executable":"make","args":["build"]}`

Exit code: 0

Output SHA-256: `a936cfa7597342406a4c81d8c35aa290dff939bd69bff50b6eb363aa4cf3247e`

## documented_run

Command: `{"executable":".venv/bin/python","args":["-m","sigvision.experiment","--quick","--require-cpp"]}`

Exit code: 0

Output SHA-256: `c650f4dd16a877ac6778fedbfdbcb2fcad7cb13e5f45280969e3623f498df82e`

Raw execution output remains in private application storage.
