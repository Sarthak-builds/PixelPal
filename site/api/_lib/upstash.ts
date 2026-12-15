// The store: Upstash Redis over its REST API (the Vercel "KV" integration sets the two variables).
// Plain fetch, so the site needs no extra npm package.
import type { Store } from "./waitlist.ts";

type Fetch = (url: string, init: { method: string; headers: Record<string, string>; body: string }) => Promise<{ ok: boolean; json(): Promise<{ result?: unknown; error?: string }> }>;

export function upstashStore(url: string, token: string, fetchFn: Fetch = fetch as unknown as Fetch): Store {
  async function command(args: (string | number)[]): Promise<unknown> {
    const response = await fetchFn(url, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(args),
    });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error("store_error");
    return data.result;
  }
  return {
    async addEmail(email, joinedAt) {
      // NX: set only when the key is new. One key per address, plus a set to list them all.
      const record = JSON.stringify({ joined_at: joinedAt, consent: true });
      const done = await command(["SET", `waitlist:email:${email}`, record, "NX"]);
      if (done !== "OK") return "exists";
      await command(["SADD", "waitlist:emails", email]);
      return "created";
    },
    async hit(key, windowSeconds) {
      const count = Number(await command(["INCR", key]));
      if (count === 1) await command(["EXPIRE", key, windowSeconds]);
      return count;
    },
  };
}
