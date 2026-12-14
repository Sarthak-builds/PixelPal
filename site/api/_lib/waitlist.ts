// Waitlist rules, with no web framework and no network: one place to test them.
// The handler in ../waitlist.ts wires this to Vercel and to the store in ./upstash.ts.

export const MAX_EMAIL_LENGTH = 254; // the SMTP limit for an address
export const RATE_LIMIT_PER_HOUR = 5; // sign-ups per visitor per hour: a start value, not measured
export const RATE_WINDOW_SECONDS = 3600;

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export interface Store {
  /** Keep an email once. "exists" when it is already on the list. */
  addEmail(email: string, joinedAt: string): Promise<"created" | "exists">;
  /** Count one hit for a key inside a time window and return the new count. */
  hit(key: string, windowSeconds: number): Promise<number>;
}

export interface Reply {
  status: number;
  body: { ok: true } | { error: "method_not_allowed" | "bad_request" | "invalid_email" | "consent_required" | "too_many_requests" | "server_error" };
}

export type Parsed =
  | { kind: "signup"; email: string }
  | { kind: "spam" } // the hidden field was filled: a bot. Answer "ok" and store nothing.
  | { kind: "error"; error: "bad_request" | "invalid_email" | "consent_required" };

export function normaliseEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

export function parseSignup(body: unknown): Parsed {
  if (typeof body !== "object" || body === null) return { kind: "error", error: "bad_request" };
  const data = body as Record<string, unknown>;
  if (typeof data.website === "string" && data.website !== "") return { kind: "spam" };
  if (data.consent !== true) return { kind: "error", error: "consent_required" };
  if (typeof data.email !== "string") return { kind: "error", error: "invalid_email" };
  const email = normaliseEmail(data.email);
  if (email.length === 0 || email.length > MAX_EMAIL_LENGTH || !EMAIL.test(email)) {
    return { kind: "error", error: "invalid_email" };
  }
  return { kind: "signup", email };
}

export async function handleSignup(
  input: { method: string | undefined; body: unknown; visitorKey: string },
  store: Store,
  now: () => Date = () => new Date(),
): Promise<Reply> {
  if (input.method !== "POST") return { status: 405, body: { error: "method_not_allowed" } };
  try {
    const hits = await store.hit(`rl:${input.visitorKey}`, RATE_WINDOW_SECONDS);
    if (hits > RATE_LIMIT_PER_HOUR) return { status: 429, body: { error: "too_many_requests" } };
    const parsed = parseSignup(input.body);
    if (parsed.kind === "error") return { status: 400, body: { error: parsed.error } };
    // A duplicate gets the same answer as a new address, so nobody can test who is on the list.
    if (parsed.kind === "signup") await store.addEmail(parsed.email, now().toISOString());
    return { status: 200, body: { ok: true } };
  } catch {
    return { status: 500, body: { error: "server_error" } };
  }
}
