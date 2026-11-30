// Offline stand-ins for dog.ceo, TheCatAPI and meme-api.com. No network is used:
// tests replace globalThis.fetch with a handler built from these helpers.

export type FetchHandler = (url: string, callIndex: number) => Response | Promise<Response>;

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

export interface FetchSpy {
  calls: string[];
  restore: () => void;
}

export function installFetch(handler: FetchHandler): FetchSpy {
  const original = globalThis.fetch;
  const calls: string[] = [];
  globalThis.fetch = ((input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const index = calls.length;
    calls.push(url);
    try {
      return Promise.resolve(handler(url, index));
    } catch (err) {
      return Promise.reject(err);
    }
  }) as typeof fetch;
  return {
    calls,
    restore: () => {
      globalThis.fetch = original;
    },
  };
}

export interface MemeFixture {
  postLink: string;
  url: string;
  title: string;
  nsfw: boolean;
}

export function meme(postLink: string, url: string, title = "A nice animal", nsfw = false): MemeFixture {
  return { postLink, url, title, nsfw };
}

/** A realistic mixed payload per service, used by the happy-path handler. */
export function happyPathHandler(url: string, callIndex: number): Response {
  const dog = url.match(/^https:\/\/dog\.ceo\/api\/breeds\/image\/random\/(\d+)$/);
  if (dog) {
    const n = Number(dog[1]);
    const message = Array.from({ length: n }, (_, i) =>
      i % 4 === 3 ? `https://images.dog.ceo/breeds/x/d${i}.gif` : `https://images.dog.ceo/breeds/x/d${i}.jpg`
    );
    return jsonResponse({ message, status: "success" });
  }
  if (url.startsWith("https://api.thecatapi.com/")) {
    const items = Array.from({ length: 10 }, (_, i) => ({
      id: i === 8 ? "cat-shared" : `cat-${callIndex}-${i}`,
      url: i === 9 ? `https://cdn2.thecatapi.com/images/c${callIndex}.gif` : `https://cdn2.thecatapi.com/images/c${callIndex}-${i}.jpg`,
    }));
    return jsonResponse(items);
  }
  const sub = url.match(/^https:\/\/meme-api\.com\/gimme\/([^/]+)\/25$/);
  if (sub) {
    const s = sub[1];
    return jsonResponse({
      memes: [
        meme(`https://redd.it/${s}-1`, `https://i.redd.it/${s}-1.jpg`),
        meme(`https://redd.it/${s}-2`, `https://i.redd.it/${s}-2.png?width=640`),
        meme(`https://redd.it/${s}-nsfw`, `https://i.redd.it/${s}-n.jpg`, "spicy", true),
        meme(`https://redd.it/${s}-mod`, `https://i.redd.it/${s}-m.jpg`, "Moderator announcement"),
        meme(`https://redd.it/${s}-gif`, `https://i.redd.it/${s}-g.gif`),
        meme("https://redd.it/shared", "https://i.redd.it/shared.webp"),
      ],
    });
  }
  return new Response("unexpected url: " + url, { status: 404 });
}
