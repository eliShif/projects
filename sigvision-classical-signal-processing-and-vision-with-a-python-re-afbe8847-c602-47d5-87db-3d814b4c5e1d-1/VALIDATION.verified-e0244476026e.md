# Reproducible validation

Verified at 2026-11-25T16:44:49.147Z (earlier validation. Its documented run was `sigvision.experiment --quick --require-cpp`, and the records below describe that run.)

Note: the latest validation, of the differentiable Gaussian splatting extension, recorded:

- tests (`.venv/bin/python -m unittest discover -s tests -v`): exit code 0, 169 tests OK, including the PyTorch splat3d test classes (not skipped). Output SHA-256 `a02f888b35335da30936deaa8bb5a26a172e097ebe04678db032d6cfcb62163f`.
- build (`make build`): exit code 0 ("Nothing to be done"; existing binary reused). Output SHA-256 `a936cfa7597342406a4c81d8c35aa290dff939bd69bff50b6eb363aa4cf3247e`.
- documented run (`.venv/bin/python -m sigvision.splat3d --quick`): exit code 0. Output SHA-256 `95706ee54f862462130f992419da309ee51e386ff582bddca202b3d215325af1`.

PyTorch 2.15.0+cpu was installed from the CPU-only index for that validation. The intermediate validations (statistical estimation and learned corner detection) are recorded in the `VALIDATION.verified-*.md` files.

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
