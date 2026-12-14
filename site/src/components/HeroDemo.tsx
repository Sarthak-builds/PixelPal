import { useState } from "react";
import { SAMPLES } from "../data/content";
import { photo } from "../lib/photos";
import { Tabs, TabsList, TabsTrigger } from "./ui/tabs";

type Key = keyof typeof SAMPLES;
const NAV = ["Search", "Explore", "People", "Documents", "Review", "Jobs", "Guide"];

// A sample app window. Sample data only; the page says so.
export function HeroDemo() {
  const [key, setKey] = useState<Key>("where");
  const a = SAMPLES[key];
  return (
    <div className="mx-auto grid min-h-[420px] w-full max-w-[860px] grid-cols-1 overflow-hidden rounded-t-xl bg-white text-left text-[#171717] shadow-[0_30px_80px_rgb(0_0_0/35%)] md:grid-cols-[170px_1fr]">
      <aside className="hidden border-r border-[#eaeaea] bg-[#fafafa] p-4 text-xs md:block">
        <b className="mb-4 block text-sm">PixelPal</b>
        {NAV.map((n) => <span key={n} className={n === "Search" ? "block rounded-md bg-white px-2 py-1 font-medium shadow-[0_0_0_1px_#eaeaea]" : "block px-2 py-1 text-[#666]"}>{n}</span>)}
      </aside>
      <div className="p-6">
        <Tabs value={key} onValueChange={(v) => setKey(v as Key)}>
          <TabsList aria-label="Sample questions" className="mb-4">
            {(Object.keys(SAMPLES) as Key[]).map((k) => <TabsTrigger key={k} value={k}>{SAMPLES[k].q}</TabsTrigger>)}
          </TabsList>
        </Tabs>
        <div key={key} className="animate-rise" aria-live="polite">
          <h3 className="mb-2 text-xl font-semibold">{a.h}</h3>
          <p className="max-w-[52ch] text-sm text-[#444]">{a.p}</p>
          <div className="my-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {a.g.map((id) => (
              <div key={id} className="relative aspect-square overflow-hidden rounded-md bg-[#eee]">
                <img src={photo(id)} alt="" loading="lazy" className={a.blur ? "size-full scale-110 object-cover blur-xl" : "size-full object-cover"} />
                {a.blur && <span className="absolute bottom-1 left-1 rounded-full border border-[#7b3fbf] bg-white px-2 py-0.5 text-[11px] font-medium text-[#7b3fbf]">Sensitive</span>}
              </div>
            ))}
          </div>
          <p className="border-t border-[#eaeaea] pt-3 font-mono text-xs text-[#666]">{a.src}</p>
        </div>
      </div>
    </div>
  );
}
