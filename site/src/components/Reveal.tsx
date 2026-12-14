import type { ReactNode } from "react";
import { useReveal } from "../lib/hooks";
import { cn } from "../lib/utils";

// Fades and lifts once when scrolled into view. `delay` staggers siblings.
export function Reveal({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  const { ref, shown } = useReveal<HTMLDivElement>();
  return (
    <div ref={ref} style={{ animationDelay: `${delay}ms` }} className={cn(shown ? "animate-rise" : "opacity-0", className)}>
      {children}
    </div>
  );
}
