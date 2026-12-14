import { useEffect, useState } from "react";
import { STAGES } from "../data/content";
import { photo } from "../lib/photos";
import { cn } from "../lib/utils";

// One photo moving through the pipeline. The active step advances by itself; hover or focus pins it.
export function ProcessingPanel() {
  const [active, setActive] = useState(0);
  const [pinned, setPinned] = useState(false);
  useEffect(() => {
    if (pinned || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = setInterval(() => setActive((a) => (a + 1) % STAGES.length), 2200);
    return () => clearInterval(id);
  }, [pinned]);
  const stage = STAGES[active];
  return (
    <aside aria-label="How one photo is processed" className="rounded-2xl border border-border bg-surface p-4 lg:sticky lg:top-8"
      onMouseLeave={() => setPinned(false)}>
      <div className="relative aspect-[4/3] overflow-hidden rounded-xl bg-bg-subtle" aria-hidden="true">
        <img src={photo(64)} alt="" className="absolute inset-0 size-full object-cover" />
        <i className="absolute inset-x-0 top-0 h-0.5 animate-scan bg-white shadow-[0_0_16px_#fff]" />
        <i className={cn("absolute left-[28%] top-[10%] size-[32%] rounded-md border-2 border-success transition-opacity duration-500", stage.id === "faces" ? "opacity-100" : "opacity-0")} />
        <i className={cn("absolute bottom-[24%] left-[12%] h-1 w-[40%] rounded bg-white/80 transition-opacity duration-500", stage.id === "ocr" || stage.id === "docs" ? "opacity-100" : "opacity-0")} />
        <i className={cn("absolute bottom-[14%] left-[12%] h-1 w-[28%] rounded bg-white/80 transition-opacity duration-500", stage.id === "ocr" || stage.id === "docs" ? "opacity-100" : "opacity-0")} />
        <span className={cn("absolute right-3 top-3 rounded-full bg-white px-2.5 py-1 text-[11px] font-medium text-[#171717] transition-all duration-500", stage.id === "places" ? "opacity-100" : "translate-y-1 opacity-0")}>Home</span>
        <span className="absolute bottom-3 right-3 rounded-full bg-black/60 px-2.5 py-1 font-mono text-[11px] text-white">{String(active + 1).padStart(2, "0")} / {STAGES.length}</span>
      </div>
      <h3 className="mb-2 mt-4 text-sm font-semibold">What happens to each photo</h3>
      <ol className="m-0 list-none p-0">
        {STAGES.map((s, i) => (
          <li key={s.id}>
            <button type="button" onMouseEnter={() => { setActive(i); setPinned(true); }} onFocus={() => { setActive(i); setPinned(true); }}
              className={cn("w-full cursor-pointer border-l-2 px-3 py-2 text-left transition-colors duration-300", i === active ? "border-accent text-text" : "border-border text-text-muted hover:text-text")}>
              <span className="flex items-center gap-2 text-sm font-medium">
                {i === active && <span className="size-1.5 animate-pulse-dot rounded-full bg-success" aria-hidden="true" />}
                {s.name}
              </span>
              <span className={cn("grid text-xs text-text-muted transition-all duration-300", i === active ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0")}>
                <span className="overflow-hidden">{s.purpose}</span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </aside>
  );
}
