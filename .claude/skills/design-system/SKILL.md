---
name: design-system
description: PixelPal's design system in context/design.md, the source of truth for every visual value. Use when building or changing any frontend UI (page, component, chart, state), touching colours, type, spacing or theme, or when another UI skill needs the tokens.
---

# PixelPal design system

`context/design.md` holds every visual value. This skill tells you how to use it.

## Precedence
1. `context/design.md`
2. this skill
3. `frontend-design`, only on axes where `design.md` is silent. Put any new value into `design.md` first.

## Steps
1. Read the sections of `context/design.md` that the task touches. Done when you can name the token for each value you need.
2. Check coverage. A value with no token is a **gap**. Stop. Propose a token in light and dark. Continue after the owner accepts it and it is in `design.md`.
3. Regenerate `tokens.css` and the theme file from `design.md`. Generated files are never edited by hand. Done when a re-run produces no diff.
4. Build with semantic tokens only. Use no raw hex, no raw px, and no arbitrary utility values.
5. Cover loading, empty, and error states for every data view.
6. Verify. Done when every value traces to a token, both themes render, focus is visible, and contrast meets WCAG AA.

## Project specifics
- Stack: Jinja2 templates, HTMX, plain CSS with custom properties. No React.
- Sensitive content (document text, document images, ID numbers) always renders masked or blurred. Reveal needs the PIN token.
- Answer cards show chips, source photos, and a "why" link to the provenance tree.
- Text uses glossary terms from `context/glossary.md`.
- The UI binds to `127.0.0.1`. Photos load by ID, never by path.

## Related skills
| Skill | Use |
|---|---|
| `design-system-create` | Write or rewrite `design.md` |
| `frontend-design` | Aesthetic direction where `design.md` is silent |
| `ui-review` | Review changed frontend files |
| `web-design-guidelines` | Interface and accessibility checks |
| `impeccable` | Design polish and critique |
