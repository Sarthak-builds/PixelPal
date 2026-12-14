---
status: accepted
---
# Landing site: Vite, React, Tailwind, shadcn-style components

**Decision (owner, 2026-12-14).** The public landing site in `site/` is a React + Vite + Tailwind v4 build with shadcn/ui-style components (Radix primitives). The owner chose this in chat when asked. It covers `site/` only.

**Scope.**
- The app UI stays Jinja2 + HTMX (ADR 0021). No React in `src/pixelpal/`.
- Design values stay in `context/design.md`. `scripts/gen_tokens.py` writes `site/src/tokens.css` (first `:root` becomes `@theme`). Tailwind utilities read those tokens.
- shadcn components are copied into `site/src/components/ui/` by hand (no CLI run), so no shadcn package is added.

**New dependencies (site only, npm).** Runtime: `react`, `react-dom`, `@radix-ui/react-accordion`, `@radix-ui/react-tabs`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`. Dev: `vite`, `@vitejs/plugin-react`, `typescript`, `@types/react`, `@types/react-dom`, `tailwindcss`, `@tailwindcss/vite`.

**Why.** The owner wants a full-fledged look with accessible, animated components. Radix gives keyboard and screen-reader behaviour for accordion, tabs, and a collapsible sidebar.

**Cost.** A Node build step for the site. The Python app and CI are unchanged. Content for FAQ and privacy exists twice (app templates, site); the app copy is the source for facts.
