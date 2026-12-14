import { PageHead } from "../components/Chrome";
import { CodeBlock } from "../components/CodeBlock";
import { ProcessingPanel } from "../components/ProcessingPanel";
import { Reveal } from "../components/Reveal";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "../components/ui/accordion";
import { FAQ, SETUP } from "../data/content";

export function HowItWorks() {
  return (
    <>
      <PageHead title="How it works" sub="Set up in six steps, then watch what PixelPal does to each photo. Run the steps in order. Each step is safe to run again." />
      <p className="mb-10 max-w-[62ch] rounded-xl border border-border bg-bg-subtle p-4 text-sm text-text-muted">You need Windows 10 or 11, Python 3.12, and <a className="text-accent underline" href="https://docs.astral.sh/uv/">uv</a>. Run the commands in the PixelPal folder.</p>
      <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_300px]">
        <ol className="m-0 list-none p-0">
          {SETUP.map((s, i) => (
            <li key={s.title} className="relative pb-8 pl-14 last:pb-0">
              {i < SETUP.length - 1 && <span className="absolute bottom-2 left-[17px] top-11 w-px bg-border" aria-hidden="true" />}
              <span className="absolute left-0 top-0 grid size-9 place-items-center rounded-full bg-text font-mono text-sm font-semibold text-bg">{i + 1}</span>
              <Reveal>
                <h3 className="mb-1 text-xl font-semibold leading-9">{s.title}</h3>
                <p className="mb-3 max-w-[60ch] text-text-muted">{s.why}</p>
                <CodeBlock code={s.code} />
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
