import { Laptop, Monitor, Smartphone } from "lucide-react";
import { Footer, PageHead, PillNav } from "../components/Chrome";
import { Reveal } from "../components/Reveal";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";

const ITEMS = [
  { icon: Monitor, name: "Windows", status: "Available now · early build", live: true, text: "Install from source with uv. A one-click installer is not ready yet.", cta: "View setup steps" },
  { icon: Smartphone, name: "Android", status: "Coming soon", live: false, text: "A companion app is in development. It will ask your computer, not a cloud.", cta: "Not available yet" },
  { icon: Laptop, name: "Mac", status: "Coming soon", live: false, text: "Planned after Windows and Android.", cta: "Not available yet" },
];

export function DownloadPage() {
  return (
    <>
      <PillNav base="../" downloadHref="./" />
      <div className="mx-auto max-w-[1080px] px-4 pb-24 pt-32">
        <PageHead title="Get PixelPal" sub="The Windows version is the first one. Other platforms follow." />
        <div className="grid gap-4 md:grid-cols-3">
          {ITEMS.map((d, i) => (
            <Reveal key={d.name} delay={i * 100}>
              <Card className={`flex h-full flex-col gap-4 p-8 transition-all duration-300 hover:-translate-y-1 ${d.live ? "border-text" : "bg-bg-subtle"}`}>
                <d.icon className="size-8" strokeWidth={1.5} />
                <h2 className="text-xl font-semibold">{d.name}</h2>
                <Badge variant={d.live ? "success" : "default"} className="self-start">{d.status}</Badge>
                <p className="flex-1 text-sm text-text-muted">{d.text}</p>
                {d.live ? <Button asChild><a href="../#/how-it-works">{d.cta}</a></Button> : <Button variant="outline" disabled>{d.cta}</Button>}
              </Card>
            </Reveal>
          ))}
        </div>
        <Reveal delay={300}>
          <p className="mt-8 rounded-xl border border-border bg-bg-subtle p-4 text-sm text-text-muted">Windows needs Windows 10 or 11, Python 3.12, and uv. Setup takes six commands. <a className="text-accent underline" href="../#/how-it-works">See the steps</a>.</p>
        </Reveal>
      </div>
      <Footer />
    </>
  );
}
