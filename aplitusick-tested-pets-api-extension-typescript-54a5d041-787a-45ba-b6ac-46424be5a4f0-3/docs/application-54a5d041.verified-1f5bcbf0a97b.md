# Extension: tested image-aggregation API and typed payload validation

## Scope

The existing project (a Hebrew organic-chemistry study site built with Next.js, React and TypeScript) contains a server route, `src/app/api/pets/route.ts`, that aggregates images from three external services (dog.ceo, TheCatAPI, meme-api.com) for the "refresh break" page. The original repository had no automated tests, and the route has no runtime schema validation. This extension adds:

- Offline automated tests for the unchanged route handler (`tests/petsRoute.test.ts`).
- A small strictly typed runtime validator for the route's payload (`src/lib/petImages.ts`) with its own tests (`tests/petImages.test.ts`).
- An in-process fake of the three upstream services (`tests/helpers/fakeServices.ts`).
- A zero-network test runner and smoke script (`scripts/`).

The route handler, UI, content and library source files were not modified. Changed original files: `package.json` (scripts added: `test`, `typecheck`, `smoke`, later `lint:extension` and `check`), `README.md` (sections appended) and `.gitignore` (patterns added, including one for the Hebrew TTS model file). No dependency was added. No before/after hash comparison was supplied. `esbuild` and `typescript`, already devDependencies, are used.

## Requirement mapping

| Requirement | What is implemented | Implementation | Tests |
|---|---|---|---|
| R05 (TypeScript) | Strict-mode TypeScript module with a `const` tuple of kinds, a derived union type, type guards (`isPetKind`), a discriminated-union result (`checkPetImage`) and a typed validation report; typed test suite and fakes; strict `tsc` project. | `src/lib/petImages.ts`, `tsconfig.pets.json` | `tests/petImages.test.ts`, `tests/petsRoute.test.ts` |
| R07 (data collection and cleaning) | Tests pin the route's cleaning behaviour: static-extension filter, de-duplication by id/postLink with first-wins, NSFW and non-content-title filtering, partial-failure tolerance via `Promise.allSettled`, parameter clamping. The validator adds a second, independent runtime check with per-reason rejection counts. | `src/app/api/pets/route.ts` (existing), `src/lib/petImages.ts` | `tests/petsRoute.test.ts`, `tests/petImages.test.ts` |

Python parity tests are not part of this project: R05's Python half is covered elsewhere and this extension is TypeScript only.

## Run

```bash
npm install
npm test
npm run typecheck
npm run smoke
```

## Behaviours verified by the tests (by design, not by execution report)

- Defaults, count clamping to 1..40, and fallback to `dog` for unknown kinds.
- `Cache-Control: no-store` header and `dynamic = "force-dynamic"` / `revalidate = 0`.
- HTTP/JSON failure of the dog service yields `502` with `{ "images": [] }`.
- Cat and funny aggregation keep results from successful requests when others fail; if all cat batches fail the route returns `200` with an empty list (an observed property of `Promise.allSettled` usage, documented here rather than changed).
- The validator rejects non-objects, bad ids, non-http(s) URLs, non-static extensions, unknown kinds, non-string captions and duplicate ids, strips unknown fields and never mutates input.

## Limitations

- Everything runs against fakes. The real dog.ceo, TheCatAPI and meme-api.com response shapes are assumed from the route's own parsing code and were not re-verified against the live services.
- The route still has no timeout, retry or runtime schema validation of upstream data; the validator is used in tests and the smoke script, not wired into the route.
- Filtering is metadata-based (extension, NSFW flag, title patterns); it does not inspect image content.
- UI components, the Hebrew TTS model and deployment are not tested. No usage, performance or learning-impact data exists.
- `npm run build` (Next.js) fetches Google Fonts and was not used as the verification build; `npm run typecheck` covers only the files listed in `tsconfig.pets.json`, not the whole site.

## Addendum: static-check scope

An earlier validation round ran the repository-wide `npm run lint` and it failed with 36 errors and 440 warnings. These findings are in original UI sources (hooks, components) that this extension deliberately does not modify. Fixing them would be a broad rewrite of unrelated code, outside this extension's scope.

Two scripts were added to `package.json` so the extension's own files can be checked on their own:

- `npm run lint:extension` runs eslint on `src/lib/petImages.ts`, `tests/` and `scripts/` only.
- `npm run check` runs `npm run typecheck` and then `npm run lint:extension`.

The repository-wide `npm run lint` is unchanged, and its pre-existing findings remain. The scoped lint is not a claim that the whole site is lint-clean.

## Addendum: smoke bundling fix and build scope

- **Smoke defect.** `scripts/smoke.mjs` bundled three entry points from different directories (`src/app/api/pets`, `src/lib`, `tests/helpers`) as an array. esbuild then mirrors the directory layout below the entries' common ancestor, so `route.mjs` was not written at the top of `node_modules/.cache/pets-build/smoke/` and the dynamic import failed with `ERR_MODULE_NOT_FOUND`. The smoke script now passes a name-to-path map (`route`, `petImages`, `fakeServices`), which fixes the output file names. `scripts/bundle.mjs` additionally throws a descriptive error if a named entry did not produce `<name>.mjs`. The test runner is unchanged: its entries all live in `tests/`, so its output layout was already flat.
- **Build scope.** `next build` needs network access to fetch the `Rubik` font from Google Fonts (`src/app/layout.tsx`, an original file that is not modified here), so it cannot be used as an offline verification build. The build step for this extension is `npm run check` (strict `tsc -p tsconfig.pets.json` followed by the scoped lint). It does not build the whole Next.js site, and no claim is made that `next build` succeeds without network access.
- **Not changed.** The repository-wide lint findings (including the `react-hooks/exhaustive-deps` warning in `src/lib/useHebrewReadAloud.ts`) belong to original sources and remain as they were.

## Addendum: changed original files and model asset handling

- **Changed original files.** `package.json` (scripts added), `README.md` (sections appended) and `.gitignore` (patterns added, including `/public/models/mms-tts-heb/onnx/model_quantized.onnx`). The route handler, UI, content and other library sources are unchanged. No before/after hash comparison was supplied.
- **Model asset.** The ~38.3 MB quantized Hebrew TTS model is git-ignored and is meant to be fetched with `node scripts/fetch-model-assets.mjs` (pinned to upstream commit 060d450, SHA-256 and size checked; see MODEL_ASSETS.md). The original `npm install` then `npm run dev` flow needs this extra step for read-aloud.
- **Not verified.** The fetch script was not executed in any recorded run, and the TTS feature is untested. The extension's tests, check and smoke commands do not load the model.
- **Unverified statements in appended README text.** "Runs without network access" reflects the use of in-process fakes; no network-isolated run was recorded. "Node.js 20 or newer" is an assumption without a recorded version check.
