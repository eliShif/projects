import { afterEach, describe, it } from "node:test";
import assert from "node:assert/strict";
import { GET, dynamic, revalidate } from "../src/app/api/pets/route";
import { FetchSpy, happyPathHandler, installFetch, jsonResponse, meme } from "./helpers/fakeServices";

interface Body {
  images: { id: string; url: string; kind: string; caption?: string }[];
}

let spy: FetchSpy | undefined;
afterEach(() => {
  spy?.restore();
  spy = undefined;
});

async function call(query: string): Promise<{ res: Response; body: Body }> {
  const res = await GET(new Request(`http://localhost/api/pets${query}`));
  return { res, body: (await res.json()) as Body };
}

describe("GET /api/pets - parameter handling", () => {
  it("defaults to dogs, count 6, and over-requests 2x to compensate for gif filtering", async () => {
    spy = installFetch(happyPathHandler);
    const { res, body } = await call("");
    assert.equal(res.status, 200);
    assert.deepEqual(spy.calls, ["https://dog.ceo/api/breeds/image/random/12"]);
    assert.equal(body.images.length, 6);
    assert.ok(body.images.every((i) => i.kind === "dog" && !/\.gif$/i.test(i.url)));
  });

  it("falls back to dog for an unknown kind", async () => {
    spy = installFetch(happyPathHandler);
    const { body } = await call("?kind=bird");
    assert.ok(body.images.length > 0);
    assert.ok(body.images.every((i) => i.kind === "dog"));
  });

  it("clamps count into [1, 40] and treats non-numeric/zero as the default", async () => {
    spy = installFetch(happyPathHandler);
    const high = await call("?count=500");
    assert.equal(spy.calls.at(-1), "https://dog.ceo/api/breeds/image/random/80");
    assert.equal(high.body.images.length, 40);

    const low = await call("?count=-5");
    assert.equal(spy.calls.at(-1), "https://dog.ceo/api/breeds/image/random/2");
    assert.equal(low.body.images.length, 1);

    await call("?count=abc");
    assert.equal(spy.calls.at(-1), "https://dog.ceo/api/breeds/image/random/12");
    await call("?count=0");
    assert.equal(spy.calls.at(-1), "https://dog.ceo/api/breeds/image/random/12");
  });

  it("disables caching on both the route config and the response headers", async () => {
    spy = installFetch(happyPathHandler);
    const { res } = await call("?kind=dog");
    assert.equal(dynamic, "force-dynamic");
    assert.equal(revalidate, 0);
    assert.match(res.headers.get("cache-control") ?? "", /no-store/);
  });
});

describe("GET /api/pets - failure handling", () => {
  it("returns 502 with an empty list when the dog service throws", async () => {
    spy = installFetch(() => {
      throw new TypeError("network down");
    });
    const { res, body } = await call("?kind=dog");
    assert.equal(res.status, 502);
    assert.deepEqual(body, { images: [] });
  });

  it("returns 502 when the dog service answers with a non-JSON body", async () => {
    spy = installFetch(() => new Response("<html>oops</html>", { status: 200 }));
    const { res } = await call("?kind=dog");
    assert.equal(res.status, 502);
  });

  it("returns an empty 200 when the dog payload lacks a message array", async () => {
    spy = installFetch(() => jsonResponse({ status: "error" }));
    const { res, body } = await call("?kind=dog");
    assert.equal(res.status, 200);
    assert.deepEqual(body.images, []);
  });

  it("keeps results from successful cat batches when one batch rejects (Promise.allSettled)", async () => {
    spy = installFetch((url, i) => {
      if (i === 1) throw new TypeError("batch 2 failed");
      return happyPathHandler(url, i);
    });
    const { res, body } = await call("?kind=cat&count=20");
    assert.equal(spy.calls.length, 3, "count 20 => ceil(30/10) = 3 parallel batches");
    assert.equal(res.status, 200);
    // two surviving batches: 8 unique jpgs each + one shared id counted once; the gif is dropped
    assert.equal(body.images.length, 17);
    assert.ok(body.images.every((c) => !c.id.startsWith("cat-1-")));
  });

  it("returns an empty 200 (not 502) when every cat batch fails - allSettled swallows the errors", async () => {
    spy = installFetch(() => new Response("not json", { status: 500 }));
    const { res, body } = await call("?kind=cat&count=10");
    assert.equal(res.status, 200);
    assert.deepEqual(body.images, []);
  });

  it("survives per-subreddit HTTP errors and rejections for the funny feed", async () => {
    spy = installFetch((url, i) => {
      if (i % 3 === 0) return new Response("rate limited", { status: 429 });
      if (i % 3 === 1) throw new TypeError("timeout");
      return happyPathHandler(url, i);
    });
    const { res, body } = await call("?kind=funny&count=40");
    assert.equal(spy.calls.length, 14);
    assert.equal(res.status, 200);
    assert.ok(body.images.length > 0);
  });
});

describe("GET /api/pets - cleaning and de-duplication", () => {
  it("de-duplicates cat ids across batches and drops non-static images", async () => {
    spy = installFetch(() =>
      jsonResponse([
        { id: "a", url: "https://c/a.jpg" },
        { id: "b", url: "https://c/b.PNG" },
        { id: "c", url: "https://c/c.gif" },
      ])
    );
    const { body } = await call("?kind=cat&count=10"); // 2 batches, identical payloads
    assert.equal(spy.calls.length, 2);
    assert.deepEqual(body.images.map((i) => i.id).sort(), ["a", "b"]);
  });

  it("filters nsfw, moderator/announcement titles and gifs, and de-duplicates by postLink", async () => {
    spy = installFetch((url) => {
      if (url.endsWith("/aww/25")) {
        return jsonResponse({
          memes: [
            meme("p1", "https://i/1.jpg", "Good boy"),
            meme("p1", "https://i/1-again.jpg", "Duplicate post link"),
            meme("p2", "https://i/2.jpg", "bad", true),
            meme("p3", "https://i/3.jpg", "Community Announcement: rules"),
            meme("p4", "https://i/4.jpg", "Weekly MEGATHREAD"),
            meme("p5", "https://i/5.gif", "animated"),
            meme("p6", "https://i/6.webp?w=100", "Webp with query"),
          ],
        });
      }
      return jsonResponse({ memes: [] });
    });
    const { body } = await call("?kind=funny&count=40");
    assert.deepEqual(body.images.map((i) => i.id).sort(), ["p1", "p6"]);
    assert.ok(body.images.every((i) => i.kind === "funny" && typeof i.caption === "string"));
    const p1 = body.images.find((i) => i.id === "p1");
    assert.equal(p1?.url, "https://i/1.jpg", "first occurrence wins");
  });

  it("aggregates from all 14 subreddits and counts a cross-subreddit duplicate once", async () => {
    spy = installFetch(happyPathHandler);
    const { body } = await call("?kind=funny&count=40");
    assert.equal(spy.calls.length, 14);
    assert.ok(spy.calls.every((u) => /^https:\/\/meme-api\.com\/gimme\/[^/]+\/25$/.test(u)));
    assert.equal(body.images.filter((i) => i.id === "https://redd.it/shared").length, 1);
    assert.ok(body.images.every((i) => !/nsfw|-mod$|-gif$/.test(i.id)));
  });
});
