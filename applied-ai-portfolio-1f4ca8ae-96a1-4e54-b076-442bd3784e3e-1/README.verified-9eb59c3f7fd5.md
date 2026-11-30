# applied-ai-portfolio: image-prompt lab (prompt contract, fidelity scoring, feedback A/B) in ts/

Image-generation prompts and the feedback used to judge them are often handled informally: free-form prompt strings, silent truncation when a prompt is too long, hand-checked outputs, and A/B readouts taken from raw feedback files that contain duplicates, contaminated users and unbalanced assignment. This component addresses that offline: it makes prompt specifications strict and reproducible, scores recorded image annotations against the spec, and turns cleaned feedback into a guarded A/B verdict that refuses to decide when the data are not trustworthy.

## What it does

An offline TypeScript image-prompt lab inside the existing ts/ package. It provides a strict image-spec contract with a deterministic compiler (three templates, token budget with recorded drops, refusal on mandatory overflow, seeds and digests), fidelity scoring of recorded annotations with Wilson intervals and a paired bootstrap, feedback cleaning, and an A/B analysis (hash assignment, sample-ratio check, user-clustered bootstrap, guarded verdict). The worker run passed 53 of 53 tests, the build, and a seeded 10-check self-check on synthetic data. No image model is called, and the results validate the pipeline, not any template.

1) Define a strict image-spec contract and a deterministic compiler with three versioned templates, a token budget with a recorded drop order, refusal when mandatory parts do not fit, and deterministic seeds and batch digests. 2) Score recorded image annotations against the spec with six fidelity checks, summarise each prompt version with Wilson intervals and compare versions with a paired bootstrap. 3) Clean raw feedback JSONL with line-level reasons and compare variants with hash assignment, a sample-ratio check, a user-clustered bootstrap and a verdict rule. 4) Provide a CLI with defined exit codes and a finite 10-check self-check on seeded synthetic data. 5) Add all of this to the existing ts/ package without changing existing source, tests or results.

## Solution and technologies

Strict-mode TypeScript modules in ts/src, reusing wilson, isNum and ValidationError from stats.ts. rng.ts supplies a seeded salted mulberry32 source. jsonl.ts provides strict parsing that names the first bad line, lenient parsing with per-line errors, and a no-overwrite writer (wx flag). imageprompt.ts validates the ImageSpec (unknown keys, unsafe characters and forbidden/subject conflicts rejected), estimates tokens, compiles prompts with templates v1_plain, v2_structured and v3_constraint_first, records dropped parts in rank order, refuses when only mandatory parts remain, and derives seeds and SHA-256 digests. fidelity.ts validates annotations, applies six checks (subject, exact count, colours, style, literal text, forbidden elements, with null when a check is not requested), joins by spec id, summarises per variant and runs compareFidelityPaired. feedback.ts cleans JSONL (reasons with line numbers, identical and conflicting duplicate event ids, users seen under both variants, superseded events, dropped extra fields, reject-ratio guard). abtest.ts provides assignVariant, sampleRatioMismatch (50/50 chi-square), pairedBootstrapCi, clusterRateDifferenceCi, decide and analyzeFeedback with verdicts ship_treatment, keep_control, inconclusive, insufficient_data and invalid_assignment. labsynthetic.ts generates seeded specs, annotations and feedback with injected defects and runs the 10-check self-check. labcli.ts (node:util parseArgs) offers --selfcheck, --write-demo, --compile, --clean, --ab and --fidelity with exit codes 0 success, 3 untrustworthy analysis, 2 invalid input, 1 failed self-check. Data flow: spec JSON → validateSpec → compilePrompt → compileBatch digest (prompts go to a separate image-generation step that is not part of this repository); annotations + specs → scoreAll → summarizeFidelity / compareFidelityPaired; raw feedback → cleanFeedback → analyzeFeedback → verdict. Tests are node:test suites (imageprompt, fidelity, feedback, abtest, labcli); labcli.test.ts spawns the compiled CLI on generated demo files. A Python wrapper test, tests/test_promptlab_typescript.py, runs the suite from the repository discovery command.

TypeScript · Node.js · node:test · npm · JSONL · prompt engineering for image models (offline contract and compiler) · bootstrap A/B analysis · Wilson interval · sample-ratio check

## Quick start

```sh
npm --prefix ts install
node ts/dist/src/labcli.js --selfcheck --seed 17
```

## Results

All results come from the worker run, on seeded synthetic data (seed 17) and generated demo files, and describe the software and the evaluation pipeline, not the quality of any template or image model. (1) Software checks: npm --prefix ts run test:lab compiled and ran 5 node:test suites: 53 tests, 53 passed, 0 failed, 0 skipped; build exited 0. (2) Self-check (node ts/dist/src/labcli.js --selfcheck --seed 17): exit 0, all_passed true, 10 of 10 checks passed. Per-check details: 3 versions x 60 specs were compiled twice with identical digests; a scene part was dropped at token budget 24 (23 tokens) and budget 8 was refused; an identical-outcomes control on 300 specs gave difference 0 and verdict inconclusive; a fidelity comparison estimated a pass-rate difference of 0.260 (95% interval 0.180 to 0.337) between control and treatment prompt versions, and the check passed (the self-check's planted-effect assertion held); feedback cleaning turned 1835 lines into 1790 events and the defects found equalled the injected ones; the A/B analysis on the cleaned synthetic feedback showed observed arm rates 0.426 vs 0.600 with a difference interval of 0.128 to 0.221 and 301/299 users, and the planted-effect assertion held; a 100 vs 300 user split gave chi-square 100.0 and verdict invalid_assignment; 10 vs 10 users gave insufficient_data; 3 of 5 lines rejected led to refusal of the file; a second write into the same demo directory was refused. (3) The CLI test spawns the compiled binary and asserts the exit codes and outputs. The estimates above come from synthetic data whose per-version error rates are assumed by the generator; they validate the pipeline and are not evidence that any template improves real images. The unrelated SQLite queue load reports in the repository are not part of this component.

## Scope and limitations

No image model is called and no pixels are read. Fidelity comes from structured annotations that are recorded or synthetic, so real image-model prompting (Flux, Imagen) is not demonstrated.

Synthetic per-version annotation error rates are assumed values that plant a known difference; recovering it validates the pipeline, not the templates. Only seed 17 was run in the self-check; other seeds were not tested and could in principle give an unlucky assignment imbalance (chi-square above 10.828) or interval.

Offline only: no live traffic, user routing, deployment or feedback loop, and nothing observes a production system. Thresholds (95% interval, 30-user and 30-spec minimums, minimum effect 0, reject ratio 0.2, 75 estimated-token budget) are uncalibrated defaults, and the token estimate is not any model's tokenizer.

The bootstrap treats users (feedback) or specs (fidelity) as independent units; cleaning drops users seen under both variants, which can bias the sample; repeated looks at growing data are not corrected for; the sample-ratio check assumes a 50/50 split of two variants.

The Python wrapper test (tests/test_promptlab_typescript.py), the earlier monitor and its parity tests, and the Python discovery suite were not run in this validation; ts/src/stats.ts and ts/src/rng.ts were not supplied for review (the Wilson interval is exercised only indirectly); the Node.js version was not recorded; the execution manifest source is an unpublished workspace without a source_unchanged confirmation.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
