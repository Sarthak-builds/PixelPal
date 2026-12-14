import { useState } from "react";
import { Check, Copy } from "lucide-react";

export function CodeBlock({ code }: { code: string }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try { await navigator.clipboard.writeText(code); } catch { return; }
    setDone(true); setTimeout(() => setDone(false), 1500);
  }
  return (
    <div className="flex overflow-hidden rounded-xl border border-[#2e2e2e] bg-[#0a0a0a]">
      <pre className="m-0 flex-1 overflow-x-auto px-4 py-3 font-mono text-sm leading-relaxed text-[#ededed]"><code>{code}</code></pre>
      <button onClick={copy} className="flex w-24 cursor-pointer items-center justify-center gap-1.5 border-l border-[#2e2e2e] bg-[#141414] text-xs font-medium text-[#ededed] transition-colors hover:bg-[#1c1c1c]" aria-label="Copy command">
        {done ? <><Check className="size-3.5" />Copied</> : <><Copy className="size-3.5" />Copy</>}
      </button>
    </div>
  );
}
