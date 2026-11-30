import { afterEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { GET } from "../src/app/api/pets/route";
import { checkPetImage, isPetKind, parsePetsResponse, validatePetImages } from "../src/lib/petImages";
import { FetchSpy, happyPathHandler, installFetch } from "./helpers/fakeServices";

let spy: FetchSpy | undefined;
afterEach(() => {
  spy?.restore();
  spy = undefined;
});

const good = { id: "a", url: "https://x.test/a.jpg", kind: "dog" };

describe("checkPetImage", () => {
  it("accepts a valid image and keeps the optional caption", () => {
    const r = checkPetImage({ ...good, kind: "funny", caption: "hi" });
    assert.deepEqual(r, { ok: true, image: { id: "a", url: good.url, kind: "funny", caption: "hi" } });
  });

  it("strips unknown fields", () => {
    const r = checkPetImage({ ...good, secret: 1 });
    assert.ok(r.ok);
    assert.deepEqual(Object.keys(r.image).sort(), ["id", "kind", "url"]);
  });

  const cases: [string, unknown, string][] = [
    ["null", null, "not-an-object"],
    ["array", [], "not-an-object"],
    ["string", "x", "not-an-object"],
    ["empty id", { ...good, id: "  " }, "bad-id"],
    ["numeric id", { ...good, id: 5 }, "bad-id"],
    ["javascript url", { ...good, url: "javascript:alert(1)//.jpg" }, "bad-url"],
    ["relative url", { ...good, url: "/a.jpg" }, "bad-url"],
    ["missing url", { id: "a", kind: "dog" }, "bad-url"],
    ["gif", { ...good, url: "https://x.test/a.gif" }, "non-static-extension"],
    ["unknown kind", { ...good, kind: "bird" }, "bad-kind"],
    ["numeric caption", { ...good, caption: 3 }, "bad-caption"],
  ];
  for (const [name, input, reason] of cases) {
    it(`rejects ${name} as ${reason}`, () => {
      assert.deepEqual(checkPetImage(input), { ok: false, reason });
    });
  }
});

describe("validatePetImages / parsePetsResponse", () => {
  it("separates valid from invalid, reports indexes and per-reason counts", () => {
    const report = validatePetImages([
      good,
      { ...good, id: "b", url: "https://x.test/b.gif" },
      { ...good, id: "a", url: "https://x.test/other.jpg" },
      null,
      { ...good, id: "c" },
    ]);
    assert.deepEqual(report.images.map((i) => i.id), ["a", "c"]);
    assert.deepEqual(report.rejected, [
      { index: 1, reason: "non-static-extension" },
      { index: 2, reason: "duplicate-id" },
      { index: 3, reason: "not-an-object" },
    ]);
    assert.deepEqual(report.reasonCounts, { "non-static-extension": 1, "duplicate-id": 1, "not-an-object": 1 });
  });

  it("does not mutate its input", () => {
    const input = [{ ...good }];
    const before = JSON.stringify(input);
    validatePetImages(input);
    assert.equal(JSON.stringify(input), before);
  });

  it("reports a non-array input instead of throwing", () => {
    assert.deepEqual(validatePetImages({}).rejected, [{ index: -1, reason: "not-an-object" }]);
    assert.deepEqual(validatePetImages(undefined).images, []);
  });

  it("rejects bodies without an images field", () => {
    assert.deepEqual(parsePetsResponse({ nope: [] }).rejected, [{ index: -1, reason: "not-an-object" }]);
    assert.deepEqual(parsePetsResponse(null).images, []);
    assert.equal(parsePetsResponse({ images: [good] }).images.length, 1);
  });

  it("isPetKind narrows only the three supported kinds", () => {
    assert.ok(isPetKind("cat") && isPetKind("dog") && isPetKind("funny"));
    assert.ok(!isPetKind("Cat") && !isPetKind(undefined) && !isPetKind(3));
  });
});

describe("route output validated against the runtime schema", () => {
  for (const kind of ["dog", "cat", "funny"] as const) {
    it(`/api/pets?kind=${kind} yields a payload with zero rejections`, async () => {
      spy = installFetch(happyPathHandler);
      const res = await GET(new Request(`http://localhost/api/pets?kind=${kind}&count=10`));
      const report = parsePetsResponse(await res.json());
      assert.deepEqual(report.rejected, []);
      assert.ok(report.images.length > 0);
      assert.ok(report.images.every((i) => i.kind === kind));
    });
  }

  it("flags a tampered payload that the route itself would never emit", async () => {
    spy = installFetch(happyPathHandler);
    const res = await GET(new Request("http://localhost/api/pets?kind=cat&count=5"));
    const body = (await res.json()) as { images: Record<string, unknown>[] };
    body.images.push({ ...body.images[0] }); // duplicate id
    body.images.push({ id: "z", url: "https://x.test/z.gif", kind: "cat" });
    const report = parsePetsResponse(body);
    assert.deepEqual(report.reasonCounts, { "duplicate-id": 1, "non-static-extension": 1 });
  });
});
