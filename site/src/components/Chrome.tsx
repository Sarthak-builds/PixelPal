import { useState, type ReactNode } from "react";
import { BookOpen, Database, Home, Mail, Menu, Monitor, Moon, PanelLeft, ShieldCheck, Info, Sun } from "lucide-react";
import { ROUTES, useSidebar, useTheme, type Route } from "../lib/hooks";
import { cn } from "../lib/utils";
import { Button } from "./ui/button";

// The waitlist page is a separate page (waitlist/), not a route of this app. No download yet.
export const WAITLIST_HREF = "waitlist/";
export const LABEL: Record<Route, string> = { home: "Home", "how-it-works": "How it works", data: "Data", privacy: "Privacy", about: "About" };
const ICON: Record<Route, typeof Home> = { home: Home, "how-it-works": BookOpen, data: Database, privacy: ShieldCheck, about: Info };
const GROUP: [string, Route[]][] = [["Overview", ["home"]], ["Learn", ["how-it-works", "data"]], ["Trust", ["privacy", "about"]]];

export function Logo({ className }: { className?: string }) {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" className={className}>
      <rect x="2" y="2" width="7" height="7" rx="1.5" fill="currentColor" /><rect x="11" y="2" width="7" height="7" rx="1.5" fill="currentColor" opacity=".45" />
      <rect x="2" y="11" width="7" height="7" rx="1.5" fill="currentColor" opacity=".45" /><rect x="11" y="11" width="7" height="7" rx="1.5" fill="currentColor" opacity=".2" />
    </svg>
  );
}

export function ThemeSwitch({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = useTheme();
  const items = [["system", Monitor], ["light", Sun], ["dark", Moon]] as const;
  return (
    <div role="group" aria-label="Theme" className={cn("grid gap-0.5 rounded-lg border border-border bg-bg p-0.5", compact ? "grid-cols-1" : "grid-cols-3")}>
      {items.map(([t, Icon]) => (
        <button key={t} type="button" aria-pressed={theme === t} aria-label={`${t} theme`} title={`${t} theme`} onClick={() => setTheme(t)}
          className={cn("flex cursor-pointer items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs transition-colors", theme === t ? "bg-surface font-medium text-text shadow-[0_0_0_1px_var(--color-border-strong)]" : "text-text-muted hover:text-text")}>
          <Icon className="size-3.5" />{!compact && <span className="capitalize">{t}</span>}
        </button>
      ))}
    </div>
  );
}

// Floating pill nav for the home and download pages.
// `base` is the path to the landing page: "" on the landing page, "../" on the waitlist page.
export function PillNav({ base = "", waitlistHref = WAITLIST_HREF }: { base?: string; waitlistHref?: string }) {
  const [open, setOpen] = useState(false);
  const { theme, cycle } = useTheme();
  const ThemeIcon = theme === "dark" ? Moon : theme === "light" ? Sun : Monitor;
  return (
    <header className="fixed left-1/2 top-4 z-30 w-[min(780px,calc(100%-2rem))] -translate-x-1/2">
      <div className="flex items-center gap-2 rounded-full bg-white p-2 pl-5 text-[#171717] shadow-[0_8px_30px_rgb(0_0_0/18%)]">
        <a href={`${base || "./"}#/home`} className="mr-auto flex items-center gap-2 font-semibold tracking-tight"><Logo />PixelPal</a>
        <nav aria-label="Pages" className="hidden gap-1 md:flex">
          {(["how-it-works", "data", "privacy", "about"] as Route[]).map((r) => (
            <a key={r} href={`${base}#/${r}`} className="rounded-full px-3 py-2 text-sm text-[#444] transition-colors hover:bg-[#f0f0f0] hover:text-black">{LABEL[r]}</a>
          ))}
        </nav>
        <button onClick={cycle} aria-label={`Theme: ${theme}. Click to change.`} title={`Theme: ${theme}`} className="grid size-9 cursor-pointer place-items-center rounded-full border border-[#ddd] bg-white transition-colors hover:bg-[#f0f0f0]"><ThemeIcon className="size-4" /></button>
        <Button asChild size="sm" className="bg-black text-white"><a href={waitlistHref}>Join the waitlist</a></Button>
        <button className="grid size-9 cursor-pointer place-items-center rounded-full md:hidden" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}><Menu className="size-5" /></button>
      </div>
      {open && (
        <nav aria-label="Pages" className="mt-2 animate-rise rounded-2xl bg-white p-2 text-[#171717] shadow-[0_8px_30px_rgb(0_0_0/18%)] md:hidden">
          {ROUTES.map((r) => <a key={r} href={`${base}#/${r}`} onClick={() => setOpen(false)} className="block rounded-xl px-4 py-3 text-sm hover:bg-[#f0f0f0]">{LABEL[r]}</a>)}
          <a href={waitlistHref} className="block rounded-xl px-4 py-3 text-sm font-medium hover:bg-[#f0f0f0]">Join the waitlist</a>
        </nav>
      )}
    </header>
  );
}

// Collapsible sidebar for the inner pages. Collapsed = icon rail with tooltips.
export function DocsShell({ route, children }: { route: Route; children: ReactNode }) {
  const { collapsed, toggle } = useSidebar();
  const [mobile, setMobile] = useState(false);
  return (
    <div className="min-h-screen md:flex">
      <header className="flex items-center justify-between border-b border-border bg-bg-subtle px-4 py-2 md:hidden">
        <a href="#/home" className="flex items-center gap-2 font-semibold"><Logo />PixelPal</a>
        <Button variant="outline" size="sm" aria-expanded={mobile} onClick={() => setMobile(!mobile)}>Menu</Button>
      </header>
      <aside id="sidebar" className={cn("flex-col gap-4 border-r border-border bg-bg-subtle p-4 transition-[width] duration-300 ease-out md:sticky md:top-0 md:flex md:h-screen md:shrink-0", collapsed ? "md:w-[68px] md:items-center md:px-2" : "md:w-[248px]", mobile ? "flex" : "hidden")}>
        <div className={cn("flex w-full items-center", collapsed ? "flex-col gap-3" : "justify-between")}>
          <a href="#/home" className="flex items-center gap-2 font-semibold tracking-tight"><Logo />{!collapsed && "PixelPal"}</a>
          <button onClick={toggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden cursor-pointer rounded-md border border-border bg-surface p-1.5 text-text-muted transition-colors hover:text-text md:block"><PanelLeft className="size-4" /></button>
        </div>
        <nav aria-label="Pages" className="w-full flex-1">
          {GROUP.map(([title, items]) => (
            <div key={title} className="mb-3">
              {!collapsed && <p className="mb-1 px-3 text-xs font-medium text-text-muted">{title}</p>}
              <ul className="m-0 list-none p-0">
                {items.map((r) => {
                  const Icon = ICON[r];
                  return (
                    <li key={r} className="group/item relative">
                      <a href={`#/${r}`} aria-current={route === r ? "page" : undefined} onClick={() => setMobile(false)}
                        className={cn("flex items-center gap-2.5 rounded-full px-3 py-2 text-sm transition-colors", collapsed && "justify-center px-2", route === r ? "bg-surface font-medium text-text shadow-[0_0_0_1px_var(--color-border)]" : "text-text-muted hover:bg-border hover:text-text")}>
                        <Icon className="size-4 shrink-0" />{!collapsed && LABEL[r]}
                      </a>
                      {collapsed && <span role="tooltip" className="pointer-events-none absolute left-full top-1/2 z-40 ml-2 -translate-y-1/2 whitespace-nowrap rounded-md bg-text px-3 py-1 text-xs text-bg opacity-0 transition-opacity group-hover/item:opacity-100">{LABEL[r]}</span>}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
        <a href={WAITLIST_HREF} title="Join the waitlist" className={cn("flex w-full items-center justify-center gap-2 rounded-full bg-text px-3 py-2 text-sm font-medium text-bg transition-opacity hover:opacity-85")}><Mail className="size-4 shrink-0" />{!collapsed && "Join the waitlist"}</a>
        <div className="w-full"><ThemeSwitch compact={collapsed} /></div>
      </aside>
      <main className="mx-auto w-full max-w-[920px] px-4 py-8 md:px-10 md:py-12">{children}</main>
    </div>
  );
}

export function PageHead({ title, sub }: { title: string; sub: string }) {
  return (
    <header className="mb-10 animate-rise">
      <h1 className="mb-3 text-4xl font-semibold md:text-5xl">{title}</h1>
      <p className="max-w-[58ch] text-lg text-text-muted">{sub}</p>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-24 border-t border-border py-8 text-sm text-text-muted">
      <div className="mx-auto flex max-w-[1080px] flex-wrap justify-between gap-4 px-4">
        <span>PixelPal · a local memory for your photo gallery</span>
        <span>Sample photos by Unsplash photographers, via Lorem Picsum. Sample data is made up.</span>
      </div>
    </footer>
  );
}
