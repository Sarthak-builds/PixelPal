import { Check, Fingerprint, MapPin, Users, CalendarDays, Images } from "lucide-react";
import { HeroDemo } from "../components/HeroDemo";
import { Reveal } from "../components/Reveal";
import { Button } from "../components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { PRINCIPLES } from "../data/content";

const ASKS = [
  { icon: Users, t: "Who was there?", d: "Name a person once. PixelPal finds them across years of photos, and asks you before it merges two faces.", q: "“Who was with me last summer?”", r: "3 people · 8 photos" },
  { icon: CalendarDays, t: "When did it happen?", d: "Dates, festivals, and ranges. “Last week” and “Diwali” both work.", q: "“Photos from Holi 2022”", r: "12 photos · 18 Mar 2022" },
  { icon: MapPin, t: "Where were we?", d: "Places and trips come from photo GPS, grouped by day. Your own names win over automatic ones.", q: "“Where did we go in May 2022?”", r: "Norway · 86 photos · 5 days" },
  { icon: Images, t: "What does it look like?", d: "Describe a photo in plain words and PixelPal finds it by what the photos look like.", q: "“A beach at sunset”", r: "24 photos" },
];

export function Home() {
  return (
    <>
      <section className="relative overflow-clip bg-[radial-gradient(60%_40%_at_15%_70%,rgb(255_190_160/55%),transparent_70%),radial-gradient(50%_35%_at_85%_60%,rgb(255_170_150/45%),transparent_70%),radial-gradient(70%_30%_at_50%_100%,var(--color-sky-glow),transparent_75%),linear-gradient(180deg,var(--color-sky-top)_0%,var(--color-sky-mid)_50%,var(--color-sky-low)_100%)] px-4 pt-36 text-center text-white">
        <p className="mx-auto mb-6 inline-flex animate-rise items-center gap-2 rounded-full border border-white/40 bg-white/15 px-4 py-1.5 text-sm text-white backdrop-blur"><span className="size-2 rounded-full bg-[#ffd36b]" aria-hidden="true" />In building. Windows first.</p>
        <h1 className="mx-auto max-w-[14ch] animate-rise text-[clamp(2.5rem,7vw,5rem)] font-semibold tracking-[-0.05em] [text-shadow:0_2px_30px_rgb(0_0_0/25%)]">Ask your photos. See the proof.</h1>
        <p style={{ animationDelay: "120ms" }} className="mx-auto mt-6 max-w-[56ch] animate-rise text-xl leading-snug text-white/90">PixelPal is a private memory for your photo gallery. It runs on your computer. Ask who, when, or where, and every answer shows the photos behind it.</p>
        <div style={{ animationDelay: "240ms" }} className="mt-8 flex animate-rise flex-wrap justify-center gap-3">
          <Button asChild variant="light" size="default" className="h-11 px-6"><a href="waitlist/">Join the waitlist</a></Button>
          <Button asChild variant="glass" className="h-11 px-6"><a href="#/how-it-works">See how it works</a></Button>
        </div>
        <p className="mb-3 mt-12 text-xs text-white/85">Sample photos from Unsplash. Not a real gallery.</p>
        <div style={{ animationDelay: "380ms" }} className="animate-rise"><HeroDemo /></div>
      </section>

      <ul className="m-0 flex list-none flex-wrap justify-center gap-x-8 gap-y-3 border-b border-border bg-bg-subtle px-4 py-8 text-sm text-text-muted">
        {["One encrypted file", "Works offline", "English and Hinglish questions", "Faces, places, and trips", "Every answer has sources"].map((f) => (
          <li key={f} className="flex items-center gap-2"><span className="size-1.5 rounded-full bg-text" />{f}</li>
        ))}
      </ul>

      <section className="mx-auto max-w-[1080px] px-4 pt-28">
        <Reveal><h2 className="mx-auto max-w-[22ch] text-center text-4xl font-semibold md:text-5xl">Four kinds of question. One place to ask.</h2></Reveal>
        <Reveal delay={80}><p className="mx-auto mt-4 max-w-[56ch] text-center text-xl text-text-muted">PixelPal turns your photos into people, places, and trips. You ask in plain words.</p></Reveal>
        <div className="mt-12 grid gap-4 md:grid-cols-2">
          {ASKS.map((a, i) => (
            <Reveal key={a.t} delay={i * 90}>
              <Card className="group h-full bg-bg-subtle transition-all duration-300 hover:-translate-y-1 hover:border-border-strong">
                <CardHeader className="p-8 pb-4">
                  <a.icon className="mb-3 size-6 text-text-muted transition-colors group-hover:text-text" />
                  <CardTitle className="text-2xl">{a.t}</CardTitle>
                  <CardDescription className="max-w-[42ch] text-base">{a.d}</CardDescription>
                </CardHeader>
                <div className="mx-8 mb-8 rounded-xl border border-border bg-surface p-4 text-sm">{a.q}<br /><span className="font-mono text-xs text-text-muted">{a.r}</span></div>
              </Card>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-[1080px] px-4 pt-28">
        <Reveal>
          <div className="grid items-center gap-8 rounded-[20px] border border-[#2e2e2e] bg-[#0a0a0a] p-8 text-[#ededed] md:grid-cols-2 md:p-12">
            <div>
              <h2 className="max-w-[16ch] text-3xl font-semibold">Your gallery never leaves your computer.</h2>
              <p className="mt-4 max-w-[42ch] text-[#a1a1a1]">PixelPal has no cloud, no account, and no upload. The memory is one encrypted file, and you can delete anything for good.</p>
              <Button asChild variant="light" className="mt-6"><a href="#/privacy">Read the privacy policy</a></Button>
            </div>
            <ul className="m-0 grid list-none gap-3 p-0">
              {["Database is encrypted. The key lives in the Windows keyring.", "The app opens only on 127.0.0.1, with a new token each launch.", "Forget removes a photo or a person from every table."].map((t) => (
                <li key={t} className="flex gap-3 text-[#d6d6d6]"><Check className="mt-1 size-4 shrink-0 text-[#3ecf6e]" />{t}</li>
              ))}
            </ul>
          </div>
        </Reveal>
      </section>

      <section className="mx-auto max-w-[1080px] px-4 pb-8 pt-28">
        <Reveal><h2 className="text-center text-3xl font-semibold md:text-4xl">Four promises.</h2></Reveal>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {PRINCIPLES.map(([t, d], i) => (
            <Reveal key={t} delay={i * 80}>
              <div className="h-full rounded-2xl border border-border p-6"><Fingerprint className="mb-3 size-5 text-text-muted" /><h3 className="mb-1 text-base font-semibold">{t}</h3><p className="text-sm text-text-muted">{d}</p></div>
            </Reveal>
          ))}
        </div>
      </section>
    </>
  );
}
