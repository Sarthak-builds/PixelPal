import { PageHead } from "../components/Chrome";
import { ProcessingPanel } from "../components/ProcessingPanel";
import { Reveal } from "../components/Reveal";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "../components/ui/accordion";
import { FAQ, STEPS } from "../data/content";

export function HowItWorks() {
  return (
    <>
      <PageHead title="How it will work" sub="PixelPal is in building. This is how it will work on your computer." />
      <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_300px]">
        <ol className="m-0 list-none p-0">
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative pb-8 pl-14 last:pb-0">
              {i < STEPS.length - 1 && <span className="absolute bottom-2 left-[17px] top-11 w-px bg-border" aria-hidden="true" />}
              <span className="absolute left-0 top-0 grid size-9 place-items-center rounded-full bg-text font-mono text-sm font-semibold text-bg">{i + 1}</span>
              <Reveal>
                <h3 className="mb-1 text-xl font-semibold leading-9">{s.title}</h3>
                <p className="mb-3 max-w-[60ch] text-text-muted">{s.why}</p>
              </Reveal>
            </li>
          ))}
        </ol>
        <ProcessingPanel />
      </div>

      <h2 className="mb-4 mt-20 text-3xl font-semibold">Questions</h2>
      <Reveal>
        <Accordion type="single" collapsible defaultValue="q0" className="overflow-hidden rounded-2xl border border-border bg-surface">
          {FAQ.map(([q, a], i) => (
            <AccordionItem key={q} value={`q${i}`}><AccordionTrigger>{q}</AccordionTrigger><AccordionContent>{a}</AccordionContent></AccordionItem>
          ))}
        </Accordion>
      </Reveal>
    </>
  );
}
