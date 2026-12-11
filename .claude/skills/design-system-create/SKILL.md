---
name: design-system-create
description: Create or rewrite PixelPal's design system in context/design.md.
disable-model-invocation: true
---

# Create the design system

Run in order. Each step ends on a stated condition.

1. **Brief.** Write a 3-line brief: who uses the UI, the mood, the main screens (search answer, people, review, documents). Done when the owner confirms the brief.
2. **Plan, pass one.** Use `frontend-design` to propose the palette as semantic roles in light and dark, one or two typefaces, and the type, spacing, radius, and shadow scales. Add a chart palette and component rules. Done when every section of `context/design.md` has a proposal.
3. **Plan, pass two.** Review the proposal against the brief. Cut anything the brief does not need. Done when each choice answers a line of the brief.
4. **Contrast table.** For each text and background pair, in both themes, compute the WCAG ratio. Done when every pair meets AA.
5. **Approval.** Show the proposal and the table. Done when the owner says yes.
6. **Write.** Write `context/design.md`. Done when no section is empty.
7. **Generate.** Regenerate `tokens.css` and the theme file from `design.md`. Generated files are never edited by hand.
8. **ADR.** Propose an ADR for any hard-to-reverse choice, such as the typeface or the colour system.
9. Update `context/progress-tracker.md`.
