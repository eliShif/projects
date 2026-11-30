# APLITUSICK — tested pets-API extension (TypeScript)

The Next.js/TypeScript organic-chemistry study site has a server route, /api/pets, that aggregates dog, cat and meme images from three third-party services (dog.ceo, TheCatAPI, meme-api.com) for a "refresh break" page. The route filters, de-duplicates, clamps parameters and tolerates partial upstream failures. The original repository had no automated tests, and the route's payload had no runtime schema check. Third-party feed data can be partial, malformed or duplicated, so the route's cleaning and failure behaviour needed repeatable offline checks.

## What it does

A tested TypeScript extension for a Next.js image-aggregation route (/api/pets, merging dog.ceo, TheCatAPI and meme-api.com). It adds an offline node:test suite that calls the real GET handler against in-process fakes of the three services, a strict-mode runtime payload validator with per-reason rejection counts, an offline smoke script and a scoped static check (strict tsc plus eslint). In the recorded runs the full test suite passed (35 of 35), and the static check and smoke run exited 0, with 8 valid images and 0 rejections per kind. All results come from synthetic fakes. The live services, UI, Hebrew TTS model (git-ignored and fetched separately by an unexecuted script), next build and repo-wide lint are not covered, and the validator is not wired into the route.

1. Add offline automated tests for the unchanged /api/pets handler. They call the exported GET with Request objects against in-process fakes of the three services, so no live service is called.
2. Add a strictly typed runtime validator (src/lib/petImages.ts) for the response payload, with per-reason rejection counts.
3. Provide a test runner and a finite smoke script that run the real handler for the dog, cat and funny kinds and validate each response.
4. Provide a declared static-check step, npm run check (strict tsc over tsconfig.pets.json, then eslint scoped to the extension files).
5. Leave the route handler, UI, content and library source files unchanged. Changed original files: package.json (scripts added), README.md (sections appended) and .gitignore (patterns added, including one for the Hebrew TTS model file). No before/after hash comparison was supplied, so the unchanged status of the route and UI rests on the documented change list.
6. Document the negative findings and the limits of the evidence.

## Solution and technologies

Base (unchanged): the Next.js App Router route handler src/app/api/pets/route.ts. It fetches from the upstream services and uses Promise.allSettled for the cat and funny feeds. It filters by static-image extension, NSFW flag and non-content titles, de-duplicates, clamps count to 1..40, sets no-store caching, and returns 502 with an empty list when the dog service fails.

Added: 
- src/lib/petImages.ts: strict TypeScript with a const tuple of kinds, a derived union type, the isPetKind type guard, a discriminated-union per-item result (checkPetImage) and list/response validation (validatePetImages, parsePetsResponse) with a typed report. It strips unknown fields and does not mutate its input. It is not wired into the route; tests and the smoke script apply it to route output.
- tests/helpers/fakeServices.ts: installFetch replaces globalThis.fetch with a recording fake and restores it; happyPathHandler simulates the three services with mixed good and bad items. This file's source was not among the inspected evidence.
- tests/petsRoute.test.ts and tests/petImages.test.ts: node:test suites.
- scripts/bundle.mjs, scripts/run-tests.mjs, scripts/smoke.mjs: esbuild-based bundling (tooling), test runner and smoke script. The smoke script passes esbuild a name-to-path map so output files are flat.
- tsconfig.pets.json: strict type-check scope.
- MODEL_ASSETS.md and scripts/fetch-model-assets.mjs: the quantized Hebrew TTS model (about 38.3 MB) is git-ignored and is meant to be fetched from a URL pinned to upstream commit 060d450 with SHA-256 and size checks. The original npm install then npm run dev flow needs this extra step for read-aloud. The extension's own commands do not need the model.

Technologies: TypeScript, Next.js route handlers, Node.js node:test, Fetch API, Promise.allSettled, esbuild (tooling).

TypeScript · Node.js node:test · Fetch API · Promise.allSettled

## Quick start

```sh
npm install
npm run smoke
```

## Results

Recorded worker commands npm install, npm test, npm run check and npm run smoke all exited 0 (VALIDATION.verified-acf316d5b4c7.md, verified 2026-11-30T09:33:35Z).
- npm test (node:test over esbuild-bundled TypeScript): 35 tests in 6 suites, 35 passed, 0 failed, 0 cancelled, 0 skipped, 0 todo. Suite sizes: 13 (checkPetImage), 5 (validatePetImages / parsePetsResponse), 4 (route output validated against the runtime schema), 4 (parameter handling), 6 (failure handling), 3 (cleaning and de-duplication).
- npm run check: strict tsc -p tsconfig.pets.json, then eslint on src/lib/petImages.ts, tests and scripts. It exited 0 with no reported findings.
- npm run smoke: dog, cat and funny each printed status=200, images=8, rejected=0 and OK, with 17 upstream calls, all faked. The 8-image counts come from synthetic fakes and are not a measure of the real services or of data quality.
Scope: these are behaviour checks against in-process fakes. No accuracy, quality, performance or live-service measurement exists.

Earlier failures, kept with their origin:
- Earlier repair round, smoke script: ERR_MODULE_NOT_FOUND because esbuild mirrored the directory layout for entry points passed as an array. Fixed with a name-to-path map; the later recorded smoke run exited 0.
- Earlier validation round, repository-wide npm run lint: 36 errors and 440 warnings in original UI sources. Not re-measured, and no recorded run executed repo-wide lint.
- Earlier round, next build: failed fetching the Rubik font from Google Fonts. It is not part of the declared build and was not re-run.
Negative findings retained: an empty 200 when all cat batches fail, the validator is not wired into the route, the static-extension regex is duplicated between route and validator with no test tying them together, and the funny-feed shuffle (sort(() => Math.random() - 0.5)) is biased.

## Scope and limitations

All tests and the smoke run use in-process fakes. The real dog.ceo, TheCatAPI and meme-api.com response shapes are assumed from the route's own parsing code and were not checked against live services. No network-isolated run was recorded.

The route has no timeout, retry or runtime schema validation of upstream data. The validator is used only in tests and the smoke script and is not wired into the route.

If every cat batch fails, the route returns 200 with an empty list instead of 502. This is documented and tested, not changed.

Filtering is metadata-based (extension, NSFW flag, title patterns) and does not inspect image content.

The ~38.3 MB Hebrew TTS ONNX model is git-ignored and must be fetched with node scripts/fetch-model-assets.mjs for read-aloud. That script was not executed in any recorded run, and the TTS feature is untested.

UI components and deployment are untested. No usage, performance or learning-impact data exists.

R05 is covered on the TypeScript side only, with no Python parity tests. R07 is covered as feed filtering and validation against fakes, not as data cleaning at scale. LLM, image-generation and monitoring requirements are not addressed.

npm run build (next build) needs network access to fetch Google Fonts and is not the verification build. npm run check covers strict tsc on tsconfig.pets.json plus a scoped lint and does not build the whole site.

The repository-wide npm run lint still reports pre-existing findings in original UI sources (36 errors, 440 warnings in an earlier round). They were not re-measured.

The Node.js 20 minimum stated in the appended README text is an unverified assumption. The phrase 'run without network access' describes the design (fakes), not a recorded network-isolated run.

No before/after hash comparison of the original files was supplied.

The test sources and tests/helpers/fakeServices.ts, scripts/bundle.mjs and scripts/run-tests.mjs were not supplied, so test coverage and fake fidelity are judged from recorded test names and documentation.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
