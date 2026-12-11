---
name: ui-review
description: Review changed PixelPal frontend files against the design system.
disable-model-invocation: true
---

# UI review

Scope: frontend files changed against `main` (`git diff main --name-only`). Done when every changed file is checked against every item below.

## Checks
1. **Token drift.** Every colour, size, space, radius, and shadow traces to a token in `context/design.md`. No raw hex, px, or arbitrary values.
2. **Generated-file drift.** Regenerating `tokens.css` and the theme file gives no diff.
3. **States.** Every data view has loading, empty, and error states.
4. **Accessibility.** Focus is visible. Contrast meets WCAG AA. Controls work by keyboard. Images have alt text.
5. **Project specifics.** Sensitive content is masked or blurred. Photos load by ID. No external network call. No inline secret.
6. **Copy.** Words match `context/glossary.md`.
7. **Screenshots.** Light and dark, desktop and 375 px width.

## Output
One line per finding: `file:line — problem — fix`. Add a severity (blocker, major, minor). End with a verdict: pass or fail.
