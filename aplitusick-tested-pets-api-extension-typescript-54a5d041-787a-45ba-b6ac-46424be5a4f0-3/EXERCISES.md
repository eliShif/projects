# Exercises: image-aggregation API

## Walkthrough

1. Run `npm test`, then read `tests/petsRoute.test.ts` next to `src/app/api/pets/route.ts`. For each test, find the line in the route that it protects.
2. Run `npm run smoke` and relate each printed line to a call of `GET`.
3. In `fakeServices.ts`, follow how a handler that throws synchronously becomes a rejected `fetch` promise, and why that matters for `Promise.allSettled`.

## Questions

1. Why does the dog route request `count * 2` images, and what test would break if it requested `count`?
2. When all cat batches fail the route returns `200` with an empty list, while a dog failure returns `502`. Is that the right contract for a client? What would change in `RefreshBreak.tsx`?
3. `checkPetImage` returns a discriminated union instead of throwing. What does the compiler let you do after `assert.ok(r.ok)`?
4. The funny feed shuffles with `sort(() => Math.random() - 0.5)`. Which tests are insensitive to ordering, and why?
5. Why can the validator catch things the route's own filter cannot?

## Change exercises

1. Add a `timeout` (for example via `AbortSignal.timeout`) to the dog fetch and write a failing test first that simulates a hanging upstream.
2. Make the route skip items that fail `checkPetImage` before returning them, and update the tests to prove that tampered upstream data no longer reaches the client.
3. Add `.avif` to the static-extension rule in both the route and the validator; add tests for both. Consider how to keep the two regexes from drifting apart.
4. Add a rejection reason for captions longer than a chosen limit and extend the report-count test.
5. Extend `happyPathHandler` with a malformed item (missing `url`) and decide where the route should handle it.
