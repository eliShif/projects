# APLITUSICK — tested pets-API extension (TypeScript)

The Next.js study site's /api/pets route aggregates dog, cat and meme images from three third-party services (dog.ceo, TheCatAPI, meme-api.com) for a "refresh break" page. It filters, de-duplicates, clamps parameters and tolerates partial upstream failures. The original repository had no automated tests, and the route's payload had no runtime schema check. Third-party feed data can arrive partial, malformed or duplicated, so the route's cleaning and failure behaviour needed repeatable offline checks.

## What it does

APLITUSICK pets API: a tested TypeScript extension for a Next.js image-aggregation route that merges dog.ceo, TheCatAPI and meme-api.com. It adds an offline node:test suite that calls the real GET handler against in-process fakes of the three services. It adds a strict-mode runtime payload validator with per-reason rejection counts, plus a finite smoke script and a scoped static check (strict tsc plus eslint). In the recorded runs, 35 of 35 tests passed and the static check and smoke run exited 0, with 8 valid images and 0 rejections per feed kind. All results come from synthetic fakes. The live services, UI, Hebrew TTS model, `next build` and repo-wide lint were not covered, and the validator is not wired into the route.

1. Add offline automated tests for the unchanged /api/pets handler. They call the exported GET with Request objects against in-process fakes of the three services, so no live service is called.
2. Add a strictly typed runtime validator (src/lib/petImages.ts) for the payload, with per-reason rejection counts.
3. Provide a test runner and a finite smoke script that run the real handler for the dog, cat and funny kinds and validate each response.
4. Provide a declared static-check step, `npm run check` (strict tsc over tsconfig.pets.json, then eslint scoped to the extension files).
5. Leave the route handler, UI, content and library source files unchanged. Changed original files: package.json (scripts added), README.md (sections appended) and .gitignore (patterns added, including one for the Hebrew TTS model file). No before/after hash comparison was supplied.
6. Document the negative findings and the limits of the evidence.

## Solution and technologies

Base: the existing Next.js (App Router) route handler src/app/api/pets/route.ts, unchanged. It fetches from the upstream services and uses Promise.allSettled for the cat and funny feeds. It filters by static-image extension, NSFW flag and non-content titles, de-duplicates, clamps `count` to 1..40 and sets no-store caching. It returns 502 with an empty list when the dog service throws. The original source is the eliShif/APLITUSICK repository at commit 060d450 (see UPSTREAM.md).

Added pieces:
- src/lib/petImages.ts: strict TypeScript with a const tuple of kinds, a derived union type, a type guard (isPetKind), a discriminated-union per-item result (checkPetImage) and list/response validation (validatePetImages, parsePetsResponse) with a typed report. It strips unknown fields and does not mutate its input. It is not wired into the route. Tests and the smoke script apply it to route output.
- tests/helpers/fakeServices.ts: installFetch replaces globalThis.fetch with a recording fake and restores it afterwards. happyPathHandler simulates the three services with mixed good and bad items.
- tests/petsRoute.test.ts and tests/petImages.test.ts: node:test suites.
- scripts/bundle.mjs, scripts/run-tests.mjs, scripts/smoke.mjs: esbuild-based bundling (tooling), test runner and smoke script. The smoke script passes esbuild a name-to-path map so the output files are flat.
- tsconfig.pets.json: strict type-check scope.

Technologies: TypeScript, Next.js route handlers, Node.js node:test, Fetch API, Promise.allSettled, esbuild (tooling).

TypeScript · Next.js · Node.js node:test · Fetch API · Promise.allSettled

## Quick start

```sh
npm install
npm run smoke
```

## Results

Worker-recorded commands: `npm install`, `npm test`, `npm run check` and `npm run smoke` all exited 0.

- `npm test` (node:test, esbuild-bundled TypeScript): 35 tests in 6 suites, 35 passed, 0 failed, 0 cancelled, 0 skipped, 0 todo. Suite sizes are 13 (checkPetImage), 5 (validatePetImages / parsePetsResponse), 4 (route output validated against the runtime schema), 4 (parameter handling), 6 (failure handling) and 3 (cleaning and de-duplication).
- `npm run check`: strict `tsc -p tsconfig.pets.json`, then eslint on src/lib/petImages.ts, tests and scripts. It completed with no reported findings.
- `npm run smoke`: dog, cat and funny each printed status=200, images=8, rejected=0 and OK, with 17 upstream calls, all faked. The 8-image counts come from the synthetic fakes. They do not measure the real services or data quality.

Scope: all results are behaviour checks against in-process fakes. No accuracy, quality, performance or live-service measurement exists.

Earlier failures, labelled by origin:
- Earlier repair round, smoke bundling defect (ERR_MODULE_NOT_FOUND): esbuild mirrored the directory layout for entry points given as an array. It did not recur after the name-to-path map fix, and the recorded smoke run exited 0.
- Earlier validation round, repository-wide `npm run lint`: 36 errors and 440 warnings in original UI sources. They are unchanged and were not re-measured. No recorded run executed repo-wide lint.
- Earlier round, `next build`: it failed fetching the Rubik font from Google Fonts. It is not part of the declared build and was not re-run.

Negative findings retained: the all-cat-batches-fail empty 200, the unwired validator, the duplicated static-extension regex, and the biased funny-feed shuffle.

## Scope and limitations

All tests and the smoke run use in-process fakes. The real dog.ceo, TheCatAPI and meme-api.com response shapes are assumed from the route's own parsing code and were not re-verified against live services. No network-isolated run was recorded.

The route has no timeout, retry or runtime schema validation of upstream data. The validator is used by tests and the smoke script and is not wired into the route.

If every cat batch fails, the route returns 200 with an empty list rather than 502. This is observed Promise.allSettled behaviour, documented and tested, not changed.

The static-extension regex is duplicated between the route and the validator, and no test pins the two together. The funny-feed shuffle uses sort(() => Math.random() - 0.5), which is not an unbiased shuffle. The tests do not depend on ordering.

Duplicate-id rejection and first-occurrence-wins de-duplication are implemented, but no test name in the recorded run shows them as separate checks.

Filtering is metadata-based (extension, NSFW flag, title patterns) and does not inspect image content.

UI components, the Hebrew TTS model and deployment are untested. No usage, performance or learning-impact data exists.

`next build` needs network access to fetch the Rubik font and was not run in the worker round. `npm run check` covers only the files in tsconfig.pets.json plus the extension files for lint. It does not build the whole site.

The repository-wide `npm run lint` still reports pre-existing findings in original UI sources. They were not re-measured, and the clean scoped lint must not be read as a clean repository lint.

The README's Node.js minimum version is an unverified assumption. No Node version or engine check appears in the worker output.

R05 is covered on the TypeScript side only, with no Python parity tests. R07 is covered as feed filtering and validation against fakes, not as data cleaning at scale. LLM, image-generation and monitoring requirements are not addressed.

No before/after hash comparison of the original files was supplied. The unchanged status of the original route and UI source rests on the documented change list.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.

## Scope clarification: files changed and model asset handling

This section clarifies goal 5 above, which listed only package.json scripts and README sections as changes.

- Unchanged: the route handler (`src/app/api/pets/route.ts`), the UI components, the content files and the other library source files.
- Original files that were changed additively: `package.json` (scripts added), `README.md` (sections appended) and `.gitignore` (patterns added, including one for the Hebrew TTS model file).
- Files added: the extension code, tests and scripts listed above, plus `MODEL_ASSETS.md`, `scripts/fetch-model-assets.mjs`, `CODE_MAP.md`, `EXERCISES.md`, `docs/application-54a5d041.md` and the `*.verified-*.md` documentation copies.
- No before/after hash comparison of the original files was supplied, so the unchanged status of the original source rests on this change list.

Model asset handling: the quantized Hebrew TTS model (`public/models/mms-tts-heb/onnx/model_quantized.onnx`, about 38.3 MB) is listed in `.gitignore` and is no longer meant to be stored in the repository tree. The original `npm install` then `npm run dev` flow therefore needs one extra step for the read-aloud feature: `node scripts/fetch-model-assets.mjs`. The script downloads the file from a URL pinned to upstream commit 060d450 and checks its SHA-256 and size (see MODEL_ASSETS.md). Limitations of this change:

- `scripts/fetch-model-assets.mjs` was not executed in any recorded run, so the download and checksum path is untested.
- The Hebrew read-aloud (TTS) feature is untested in this extension. The tests, `npm run check` and the smoke run do not load the model.
- The extension's own commands (`npm test`, `npm run check`, `npm run smoke`) do not need the model file.

## Documentation index correction

`README.md` contains several appended "Current verified documentation" and "Current version" blocks. Some link to superseded copies (for example `README.verified-07ba0132309b.md` and `README.verified-c66c319d4a87.md`). This file, `README.verified-202c0c059158.md`, is the corrected reference for the extension. Where the appended `README.md` text differs from it, this file takes precedence.

Two statements in the appended `README.md` text are stronger than the recorded evidence:

- "All three commands run without network access" describes the design (fetch is replaced by in-process fakes). No network-isolated run was recorded.
- "Requires Node.js 20 or newer" is an assumption. No Node.js version or engine check was recorded.
