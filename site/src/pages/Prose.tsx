import { PageHead } from "../components/Chrome";
import { Reveal } from "../components/Reveal";
import { ABOUT, PRINCIPLES, PRIVACY } from "../data/content";

export function Privacy() {
  return (
    <>
      <PageHead title="Privacy policy" sub="Last updated 14 December 2026. This describes what the software does. It is not legal advice." />
      <article className="max-w-[68ch]">
        {PRIVACY.map(([h, p], i) => (
          <Reveal key={h} delay={i * 30}><h2 className="mb-2 mt-10 text-2xl font-semibold">{h}</h2><p className="text-text-muted">{p}</p></Reveal>
        ))}
      </article>
    </>
  );
}

export function About() {
  return (
    <>
      <PageHead title="About PixelPal" sub="A local memory for a personal photo gallery." />
      <article className="max-w-[68ch]">
        {ABOUT.slice(0, 1).map(([h, p]) => <Reveal key={h}><h2 className="mb-2 text-2xl font-semibold">{h}</h2><p className="text-text-muted">{p}</p></Reveal>)}
        <Reveal><h2 className="mb-3 mt-10 text-2xl font-semibold">Principles</h2></Reveal>
        <ul className="m-0 grid list-none gap-3 p-0">
          {PRINCIPLES.map(([t, d], i) => <Reveal key={t} delay={i * 70}><li className="rounded-xl border border-border p-4"><b>{t}.</b> <span className="text-text-muted">{d}</span></li></Reveal>)}
        </ul>
        {ABOUT.slice(1).map(([h, p]) => <Reveal key={h}><h2 className="mb-2 mt-10 text-2xl font-semibold">{h}</h2><p className="text-text-muted">{p}</p></Reveal>)}
      </article>
    </>
  );
}
