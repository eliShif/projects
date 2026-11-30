// Finite, offline smoke run: calls the real /api/pets GET handler for each kind with
// fetch replaced by in-process fakes, then validates the responses at runtime.
// Exits non-zero on any failure. No network access is performed.
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { bundle, root } from "./bundle.mjs";

// Entry points are given as a name -> path map so that output file names are fixed
// (route.mjs, petImages.mjs, fakeServices.mjs). With a plain array esbuild mirrors the
// directory layout below the entries' common ancestor, which put the outputs in
// nested folders and made the imports below fail with ERR_MODULE_NOT_FOUND.
const out = await bundle(
  {
    route: join(root, "src/app/api/pets/route.ts"),
    petImages: join(root, "src/lib/petImages.ts"),
    fakeServices: join(root, "tests/helpers/fakeServices.ts"),
  },
  "smoke"
);
const load = (name) => import(pathToFileURL(join(out, name)).href);
const route = await load("route.mjs");
const lib = await load("petImages.mjs");
const fake = await load("fakeServices.mjs");

const spy = fake.installFetch(fake.happyPathHandler);
let failed = false;
try {
  for (const kind of ["dog", "cat", "funny"]) {
    const res = await route.GET(new Request(`http://localhost/api/pets?kind=${kind}&count=8`));
    const report = lib.parsePetsResponse(await res.json());
    const ok = res.status === 200 && report.images.length > 0 && report.rejected.length === 0;
    console.log(`${kind}: status=${res.status} images=${report.images.length} rejected=${report.rejected.length} ${ok ? "OK" : "FAIL"}`);
    if (!ok) failed = true;
  }
} finally {
  spy.restore();
}
console.log(`upstream calls (all faked): ${spy.calls.length}`);
process.exit(failed ? 1 : 0);
