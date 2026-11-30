# APLITUSICK pets API: tested TypeScript extension

The study site's /api/pets route aggregates dog, cat and meme images from three third-party services (dog.ceo, TheCatAPI, meme-api.com) for a "refresh break" page. The route filters, de-duplicates and clamps parameters, but the original repository had no automated tests and the route's payload had no runtime schema check. Third-party feed data can arrive in partial, malformed or duplicated form, so the route's cleaning and failure behaviour needed to be pinned by repeatable offline checks.

## What it does

A tested TypeScript extension for the Next.js study site's /api/pets image-aggregation route. It adds a strict-mode runtime payload validator with per-reason rejection counts, and a node:test suite that calls the real GET handler against in-process fakes of dog.ceo, TheCatAPI and meme-api.com. The suite covers parameter clamping, no-store caching, 502 on dog-service failure, partial-failure tolerance with Promise.allSettled, filtering and de-duplication. It also includes an offline smoke script and a scoped `npm run check` (strict tsc plus eslint on the extension files). In the recorded runs, `npm test` passed 35 of 35 tests and `npm run check` and `npm run smoke` exited 0, all against synthetic fakes. The live services, UI, Hebrew TTS model, `next build` and repo-wide lint are not covered.

1. Add offline automated tests for the unchanged /api/pets handler that call the exported GET with Request objects against in-process fakes of the three services. No live service is called.
2. Add a strictly typed runtime validator (src/lib/petImages.ts) for the payload, with per-reason rejection counts.
3. Provide a test runner and a finite smoke script that run the real handler for the dog, cat and funny kinds and validate each response.
4. Provide a declared static-check build step, `npm run check` (strict tsc over tsconfig.pets.json, then eslint scoped to the extension files).
5. Leave the original application source (route handler, UI, content and library files) unchanged. Changed original files: package.json (scripts test, typecheck, smoke, lint:extension and check added), README.md (sections appended) and .gitignore (patterns added, including one for the Hebrew TTS model file, which must then be fetched with node scripts/fetch-model-assets.mjs; that script was not executed in any recorded run). No before/after hash comparison of the original files was supplied.
6. Document the negative findings and the limits of the evidence.

## Solution and technologies

Next.js (App Router) route handler src/app/api/pets/route.ts, unchanged. It fetches from the upstream services, uses Promise.allSettled for the cat and funny feeds, filters by static-image extension, NSFW flag and non-content titles, de-duplicates, clamps `count` to 1..40, and sets no-store caching. It returns 502 with an empty list when the dog service throws.

Added pieces:
- src/lib/petImages.ts: strict TypeScript with a const tuple of kinds, a derived union type, type guards (isPetKind), a discriminated-union per-item result (checkPetImage), and list/response validation (validatePetImages, parsePetsResponse) with a typed report. The validator implements checks for non-objects, bad ids, non-http(s) URLs, non-static extensions, unknown kinds, non-string captions and duplicate ids. It strips unknown fields and does not mutate its input. It is not wired into the route; tests and the smoke script apply it to route output.
- tests/helpers/fakeServices.ts: installFetch replaces globalThis.fetch with a recording fake and restores it afterwards. happyPathHandler simulates the three services with mixed good and bad items. This helper's internals were not among the inspected files.
- tests/petsRoute.test.ts and tests/petImages.test.ts: node:test suites.
- scripts/bundle.mjs, scripts/run-tests.mjs, scripts/smoke.mjs: esbuild bundling, test runner and smoke script. The smoke script passes esbuild a name-to-path map so the output files are fixed (route.mjs, petImages.mjs, fakeServices.mjs). bundle.mjs throws a clear error if a named entry did not produce its .mjs file.
- tsconfig.pets.json: strict type-check scope.

TypeScript · Next.js (App Router route handlers) · Node.js node:test · Fetch API / Promise.allSettled

## Quick start

```sh
npm install
npm run smoke
```

## Results

Worker-recorded commands: `npm install`, `npm test`, `npm run check` and `npm run smoke` all exited 0.

- `npm test` (node:test, esbuild-bundled TypeScript): 35 tests in 6 suites, 35 passed, 0 failed, 0 cancelled, 0 skipped, 0 todo. Suite sizes are 13 (checkPetImage), 5 (validatePetImages / parsePetsResponse), 4 (route output validated against the runtime schema), 4 (parameter handling), 6 (failure handling) and 3 (cleaning and de-duplication).
- `npm run check`: strict `tsc -p tsconfig.pets.json` followed by eslint on src/lib/petImages.ts, tests and scripts. It completed with no reported findings.
- `npm run smoke`: dog, cat and funny each printed status=200, images=8, rejected=0 and OK, with 17 upstream calls, all faked. The 8-image counts come from the synthetic fakes. They are not a measure of the real services or of data quality.

Scope: all results are behaviour checks against in-process fakes. No accuracy, quality, performance or live-service measurement exists.

Earlier failures, labelled by origin:
- Earlier repair round, smoke bundling defect (ERR_MODULE_NOT_FOUND): esbuild mirrored the directory layout for entry points given as an array. It did not recur after the name-to-path map fix, and the recorded smoke run exited 0. This is the only resolved historical failure.
- Earlier validation round, repository-wide `npm run lint`: 36 errors and 440 warnings in original UI sources, including the react-hooks/exhaustive-deps warning in useHebrewReadAloud.ts. These findings are unchanged and not re-measured. No recorded run executed repo-wide lint, so there is no evidence they changed.
- Earlier round, `next build`: it failed fetching the Rubik font from Google Fonts. `next build` is not part of the declared build and was not re-run.

Negative findings retained: the all-cat-batches-fail empty 200, the unwired validator, the duplicated static-extension regex, and the biased funny-feed shuffle.

## Scope and limitations

All tests and the smoke run use in-process fakes. The real dog.ceo, TheCatAPI and meme-api.com response shapes are assumed from the route's own parsing code and were not re-verified against live services. No network-isolated run was recorded.

The route still has no timeout, retry or runtime schema validation of upstream data. The validator is used by tests and the smoke script and is not wired into the route.

If every cat batch fails, the route returns 200 with an empty list rather than 502. This is observed Promise.allSettled behaviour. It is documented and tested, not changed.

The static-extension regex is duplicated between the route and the validator, and no test pins the two together, so they could drift apart. The funny-feed shuffle uses sort(() => Math.random() - 0.5), which is not an unbiased shuffle. The tests do not depend on ordering.

Duplicate-id rejection and first-occurrence-wins de-duplication are implemented in code, but no test name in the recorded run shows them as separate checks.

Filtering is metadata-based (extension, NSFW flag, title patterns) and does not inspect image content.

`next build` needs network access to fetch the Rubik font from Google Fonts in the original layout.tsx. It is not part of the declared build and was not run in the worker round. `npm run check` covers only the files in tsconfig.pets.json plus the extension files for lint (src/lib/petImages.ts, tests/ and scripts/), and does not build the whole site.

The repository-wide `npm run lint` still reports errors and warnings in original UI sources, including the react-hooks/exhaustive-deps warning in useHebrewReadAloud.ts. They are unchanged and were not re-measured. The clean scoped lint must not be read as a clean lint of the repository.

UI components, the Hebrew TTS model and deployment are untested. No usage, performance or learning-impact data exists.

R05 is covered on the TypeScript side only, with no Python parity component. R07 is covered as feed filtering, de-duplication and validation against fakes, not as data cleaning at scale. The job's LLM, image-generation and monitoring requirements are not addressed.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
