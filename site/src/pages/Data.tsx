import { Ban } from "lucide-react";
import { PageHead } from "../components/Chrome";
import { Reveal } from "../components/Reveal";
import { NEVER, STORED } from "../data/content";

export function Data() {
  return (
    <>
      <PageHead title="Data" sub="What PixelPal holds about your gallery, where it lives, and how to remove it. The app's own Data page shows live counts for your library." />
      <Reveal>
        <div className="overflow-x-auto rounded-2xl border border-border bg-surface">
          <table className="w-full border-collapse text-left text-sm">
            <thead><tr className="border-b border-border text-text-muted"><th className="p-4 font-medium">Kind</th><th className="p-4 font-medium">What it holds</th><th className="p-4 font-medium">How to remove it</th></tr></thead>
            <tbody>
              {STORED.map(([k, h, r]) => (
                <tr key={k} className="border-b border-border transition-colors last:border-b-0 hover:bg-bg-subtle"><td className="p-4 font-medium">{k}</td><td className="p-4 text-text-muted">{h}</td><td className="p-4 font-mono text-xs">{r}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Reveal>
      <Reveal delay={100}>
        <div className="mt-8 rounded-2xl border border-border bg-bg-subtle p-6">
          <h2 className="mb-3 text-xl font-semibold">What is never stored</h2>
          <ul className="m-0 grid list-none gap-2 p-0">{NEVER.map((n) => <li key={n} className="flex gap-3 text-text-muted"><Ban className="mt-1 size-4 shrink-0 text-danger" />{n}</li>)}</ul>
        </div>
      </Reveal>
    </>
  );
}
