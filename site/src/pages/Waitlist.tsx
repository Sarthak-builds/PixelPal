import { useState, type FormEvent } from "react";
import { Laptop, Monitor, Smartphone } from "lucide-react";
import { Footer, PageHead, PillNav } from "../components/Chrome";
import { Reveal } from "../components/Reveal";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";

// No download yet: every platform is in building or planned.
const ITEMS = [
  { icon: Monitor, name: "Windows", status: "In building", live: true, text: "The first version. It runs on your computer and keeps your photos there." },
  { icon: Smartphone, name: "Android", status: "Planned", live: false, text: "A companion app, after Windows. It will ask your computer, not a cloud." },
  { icon: Laptop, name: "Mac", status: "Planned", live: false, text: "After Windows and Android." },
];

const MESSAGES = {
  invalid_email: "That email address does not look right. Check it and try again.",
  consent_required: "Tick the box so we know you agree to the email.",
  too_many_requests: "Too many tries from this connection. Try again in an hour.",
  failed: "The list could not be reached. Try again in a minute.",
} as const;

type State = { step: "idle" } | { step: "sending" } | { step: "done" } | { step: "error"; message: string };

export function WaitlistPage() {
  const [state, setState] = useState<State>({ step: "idle" });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setState({ step: "sending" });
    try {
      const response = await fetch("/api/waitlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: form.get("email"), consent: form.get("consent") === "on", website: form.get("website") ?? "" }),
      });
      if (response.ok) return setState({ step: "done" });
      const data = (await response.json().catch(() => ({}))) as { error?: keyof typeof MESSAGES };
      setState({ step: "error", message: MESSAGES[data.error ?? "failed"] ?? MESSAGES.failed });
    } catch {
      setState({ step: "error", message: MESSAGES.failed });
    }
  }

  return (
    <>
      <PillNav base="../" waitlistHref="./" />
      <div className="mx-auto max-w-[1080px] px-4 pb-24 pt-32">
        <PageHead title="PixelPal is in building" sub="There is nothing to download yet. Join the waitlist and we will send you one email when the first version is ready." />

        <Reveal>
          <Card className="mx-auto mb-10 max-w-[560px] p-8">
            {state.step === "done" ? (
              <div role="status" aria-live="polite">
                <h2 className="text-xl font-semibold">You are on the list.</h2>
                <p className="mt-2 text-text-muted">We will email you once, when PixelPal is ready. Nothing else.</p>
              </div>
            ) : (
              <form onSubmit={submit} noValidate className="grid gap-4">
                <label className="grid gap-2 text-sm font-medium">
                  Email address
                  <input name="email" type="email" required autoComplete="email" inputMode="email" maxLength={254} placeholder="you@example.com"
                    className="h-11 rounded-xl border border-border-strong bg-surface px-4 text-base font-normal outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent" />
                </label>
                {/* A field real people never see. A bot fills it, and the server then stores nothing. */}
                <div aria-hidden="true" className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
                  <label>Website<input name="website" type="text" tabIndex={-1} autoComplete="off" /></label>
                </div>
                <label className="flex items-start gap-3 text-sm text-text-muted">
                  <input name="consent" type="checkbox" required className="mt-1 size-4 accent-[var(--color-accent)]" />
                  <span>I agree that you store my email address and the date I joined, and email me once when PixelPal is ready. I can ask to be removed at any time.</span>
                </label>
                <Button type="submit" disabled={state.step === "sending"} className="h-11">{state.step === "sending" ? "Joining…" : "Join the waitlist"}</Button>
                <p role="alert" aria-live="assertive" className="min-h-5 text-sm text-[var(--color-danger)]">{state.step === "error" ? state.message : ""}</p>
              </form>
            )}
          </Card>
        </Reveal>

        <div className="grid gap-4 md:grid-cols-3">
          {ITEMS.map((d, i) => (
            <Reveal key={d.name} delay={i * 100}>
              <Card className={`flex h-full flex-col gap-4 p-8 ${d.live ? "border-text" : "bg-bg-subtle"}`}>
                <d.icon className="size-8" strokeWidth={1.5} />
                <h2 className="text-xl font-semibold">{d.name}</h2>
                <Badge variant={d.live ? "success" : "default"} className="self-start">{d.status}</Badge>
                <p className="flex-1 text-sm text-text-muted">{d.text}</p>
              </Card>
            </Reveal>
          ))}
        </div>

        <Reveal delay={300}>
          <p className="mt-8 rounded-xl border border-border bg-bg-subtle p-4 text-sm text-text-muted">We keep your email address and the date you joined, and nothing else. We use it only for the one email. The site sets no cookies and has no analytics. <a className="text-accent underline" href="../#/privacy">Read the privacy page</a>.</p>
        </Reveal>
      </div>
      <Footer />
    </>
  );
}
