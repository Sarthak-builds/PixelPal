// Vercel function: POST /api/waitlist  { email, consent: true, website: "" }
// It keeps the address and the date, nothing else. The visitor's address is never stored: it is
// hashed with a secret salt only to count sign-ups per hour, and that counter expires.
import { createHash } from "node:crypto";
import { handleSignup } from "./_lib/waitlist.ts";
import { upstashStore } from "./_lib/upstash.ts";

interface Req {
  method?: string;
  body?: unknown;
  headers: Record<string, string | string[] | undefined>;
  socket?: { remoteAddress?: string };
}
interface Res {
  status(code: number): Res;
  setHeader(name: string, value: string): void;
  json(body: unknown): void;
}

function first(value: string | string[] | undefined): string {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

export default async function handler(req: Req, res: Res): Promise<void> {
  res.setHeader("Cache-Control", "no-store");
  const url = process.env.KV_REST_API_URL ?? process.env.UPSTASH_REDIS_REST_URL;
  const token = process.env.KV_REST_API_TOKEN ?? process.env.UPSTASH_REDIS_REST_TOKEN;
  const salt = process.env.WAITLIST_SALT;
  if (!url || !token || !salt) {
    res.status(500).json({ error: "server_error" });
    return;
  }
  const address = first(req.headers["x-forwarded-for"]).split(",")[0].trim() || req.socket?.remoteAddress || "unknown";
  const visitorKey = createHash("sha256").update(`${salt}:${address}`).digest("hex");
  const reply = await handleSignup({ method: req.method, body: req.body, visitorKey }, upstashStore(url, token));
  res.status(reply.status).json(reply.body);
}
