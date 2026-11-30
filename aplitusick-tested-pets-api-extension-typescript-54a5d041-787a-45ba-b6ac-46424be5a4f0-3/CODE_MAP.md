# Code map: image-aggregation API and its tests

| Path | Role |
|---|---|
| `src/app/api/pets/route.ts` | Existing Next.js route handler. `GET` parses `kind` and `count`, calls `fetchDogs`, `fetchCats` or `fetchFunny`, returns JSON with no-cache headers or `502` on a thrown error. Cats and funny use `Promise.allSettled`, de-duplication and filters. |
| `src/lib/petImages.ts` | Added. Types (`PetKind`, `PetImage`), guard `isPetKind`, per-item check `checkPetImage`, list validation `validatePetImages`, response validation `parsePetsResponse`. |
| `tests/helpers/fakeServices.ts` | Added. `installFetch` replaces `globalThis.fetch`, records calls and restores it; `happyPathHandler` simulates the three upstream services with mixed good and bad items. |
| `tests/petsRoute.test.ts` | Added. Route behaviour: parameters, caching, failure modes, filtering, de-duplication. |
| `tests/petImages.test.ts` | Added. Validator unit tests and route-output-versus-schema integration tests. |
| `scripts/bundle.mjs` | Added. esbuild bundling helper (output in `node_modules/.cache/pets-build`). |
| `scripts/run-tests.mjs` | Added. Bundles `tests/*.test.ts` and runs them with `node --test`. |
| `scripts/smoke.mjs` | Added. Finite offline run of the handler for each kind plus validation. |
| `tsconfig.pets.json` | Added. Strict type-check scope for the files above. |

## Flow of a test

1. `installFetch(handler)` swaps in a fake `fetch` and records requested URLs.
2. The test builds a `Request` and calls the real exported `GET`.
3. Assertions run on the status, headers, JSON body and the recorded URLs.
4. `afterEach` restores the original `fetch`.

## Reading order

`route.ts` → `fakeServices.ts` → `petsRoute.test.ts` → `petImages.ts` → `petImages.test.ts` → `scripts/`.
