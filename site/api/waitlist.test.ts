import test from "node:test";
import assert from "node:assert/strict";
import { handleSignup, parseSignup, RATE_LIMIT_PER_HOUR, type Store } from "./_lib/waitlist.ts";
import { upstashStore } from "./_lib/upstash.ts";

class FakeStore implements Store {
  emails = new Map<string, string>();
  hits = new Map<string, number>();
  async addEmail(email: string, joinedAt: string) {
    if (this.emails.has(email)) return "exists" as const;
    this.emails.set(email, joinedAt);
    return "created" as const;
  }
  async hit(key: string) {
    const n = (this.hits.get(key) ?? 0) + 1;
    this.hits.set(key, n);
    return n;
  }
}
const NOW = () => new Date("2026-12-14T12:00:00Z");
const post = (body: unknown, visitorKey = "v1") => ({ method: "POST", body, visitorKey });

test("a valid email with consent is stored lowercase with the date", async () => {
  const store = new FakeStore();
  const reply = await handleSignup(post({ email: "  Asha@Example.COM ", consent: true, website: "" }), store, NOW);
  assert.deepEqual(reply, { status: 200, body: { ok: true } });
  assert.equal(store.emails.get("asha@example.com"), "2026-12-14T12:00:00.000Z");
});

test("a duplicate gets the same answer and is not stored twice", async () => {
  const store = new FakeStore();
  await handleSignup(post({ email: "a@b.co", consent: true }), store, NOW);
  const again = await handleSignup(post({ email: "A@B.co", consent: true }), store, NOW);
  assert.deepEqual(again, { status: 200, body: { ok: true } });
  assert.equal(store.emails.size, 1);
});

test("consent is required", async () => {
  const store = new FakeStore();
  const reply = await handleSignup(post({ email: "a@b.co", consent: false }), store, NOW);
  assert.equal(reply.status, 400);
  assert.equal(store.emails.size, 0);
});

test("bad emails are refused", () => {
  for (const email of ["", "no-at", "a@b", "a b@c.de", "x".repeat(250) + "@b.co", 42]) {
    assert.deepEqual(parseSignup({ email, consent: true }), { kind: "error", error: "invalid_email" });
  }
});

test("the hidden field marks a bot: answer ok and store nothing", async () => {
  const store = new FakeStore();
  const reply = await handleSignup(post({ email: "a@b.co", consent: true, website: "http://spam" }), store, NOW);
  assert.deepEqual(reply, { status: 200, body: { ok: true } });
  assert.equal(store.emails.size, 0);
});

test("only POST is accepted", async () => {
  const reply = await handleSignup({ method: "GET", body: undefined, visitorKey: "v" }, new FakeStore(), NOW);
  assert.equal(reply.status, 405);
});

test("a visitor is limited per hour", async () => {
  const store = new FakeStore();
  let last = 200;
  for (let i = 0; i <= RATE_LIMIT_PER_HOUR; i++) {
    last = (await handleSignup(post({ email: `a${i}@b.co`, consent: true }), store, NOW)).status;
  }
  assert.equal(last, 429);
});

test("a store failure gives a plain server error, not details", async () => {
  const broken: Store = { addEmail: async () => { throw new Error("secret detail"); }, hit: async () => 1 };
  const reply = await handleSignup(post({ email: "a@b.co", consent: true }), broken, NOW);
  assert.deepEqual(reply, { status: 500, body: { error: "server_error" } });
});

test("the Upstash store sends SET NX then SADD, and INCR then EXPIRE on the first hit", async () => {
  const sent: unknown[][] = [];
  const answers: unknown[] = ["OK", 1, 1, 1];
  const fakeFetch = async (_url: string, init: { body: string; headers: Record<string, string> }) => {
    sent.push(JSON.parse(init.body));
    assert.equal(init.headers.Authorization, "Bearer T");
    return { ok: true, json: async () => ({ result: answers.shift() }) };
  };
  const store = upstashStore("https://x", "T", fakeFetch);
  assert.equal(await store.addEmail("a@b.co", "2026-12-14T12:00:00Z"), "created");
  assert.equal(await store.hit("rl:v", 3600), 1);
  assert.deepEqual(sent.map((c) => c[0]), ["SET", "SADD", "INCR", "EXPIRE"]);
  assert.equal(sent[0][3], "NX");
});

test("the Upstash store reports an existing email without adding it to the set", async () => {
  const sent: unknown[][] = [];
  const fakeFetch = async (_u: string, init: { body: string }) => {
    sent.push(JSON.parse(init.body));
    return { ok: true, json: async () => ({ result: null }) };
  };
  assert.equal(await upstashStore("https://x", "T", fakeFetch).addEmail("a@b.co", "d"), "exists");
  assert.equal(sent.length, 1);
});
