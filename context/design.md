# PixelPal — Design System

Every visual value lives here and nowhere else. `static/tokens.css` is generated from section 2, sections 4 to 7 and section 13 by `scripts/gen_tokens.py`. Never edit it by hand. Approved by the owner on 2026-12-14. ADR 0022.

## 1. Brief
1. Who: one owner on a Windows laptop. They search their own photos and fix what the system got wrong. Sensitive photos (IDs) are on screen, so privacy must be visible.
2. Mood: Geist-style (Vercel principles). Monochrome, quiet, precise. Near-black and near-white surfaces, 1px borders, very light shadows, one blue accent. Photos are the only colour. Dense, not decorative.
3. Screens: launcher search box, answer card with photo grid, people and corrections, review queue, documents (masked text, reveal), why tree, jobs.

## 2. Colour (light and dark, semantic roles)
The theme follows the system (`prefers-color-scheme`) until the owner picks System, Light, or Dark with the toggle. The choice is kept in the browser (`data-theme` on `<html>`; no attribute means System). Updated 2026-12-14 (landing page and sidebar; ADR 0022 note).

| Role | Light | Dark |
|---|---|---|
| `bg` | #ffffff | #0a0a0a |
| `bg-subtle` | #fafafa | #111111 |
| `surface` | #ffffff | #141414 |
| `border` | #eaeaea | #2e2e2e |
| `border-strong` (input outline, needs 3:1) | #8f8f8f | #6f6f6f |
| `text` | #171717 | #ededed |
| `text-muted` | #666666 | #a1a1a1 |
| `accent` | #0068d6 | #52a8ff |
| `on-accent` | #ffffff | #000000 |
| `success` | #117a3c | #3ecf6e |
| `warning` | #8f5200 | #f5a524 |
| `danger` | #c4262e | #ff6369 |
| `sensitive` | #7b3fbf | #bf8fff |

Rules: `sensitive` marks blurred, masked, and reveal states only; the accent never does. No faint-text role. Disabled controls use `text-muted` at 50% opacity (exempt from AA).

Contrast, worst case on `bg-subtle` or `surface` (WCAG; AA needs 4.5, outlines 3.0):

| Pair | Light | Dark |
|---|---|---|
| text | 17.18 | 15.74 |
| text-muted | 5.50 | 7.13 |
| accent | 5.09 | 7.37 |
| success | 5.19 | 9.08 |
| warning | 5.96 | 9.03 |
| danger | 5.49 | 6.35 |
| sensitive | 6.09 | 7.53 |
| on-accent on accent | 5.31 | 8.40 |
| border-strong on bg-subtle / surface | 3.10 / 3.23 | 3.67 (on surface) |

## 3. Chart palette
Five series, in order: `accent`, `success`, `warning`, `danger`, `sensitive`. Every series also has a label or a shape; colour is never the only signal.

## 4. Typography
- Geist Sans (text), Geist Mono (ids, hashes, masked numbers, source lines). Vendored in `static/fonts/`, no CDN. Fallback: system-ui, ui-monospace.
- Sizes (px): 12, 14, 16, 20, 24, 32. Body is 14. Line height 1.5 (body), 1.2 (headings). Weights 400, 500, 600.

## 5. Spacing
4 px base. Steps (px): 4, 8, 12, 16, 24, 32, 48.

## 6. Radius
Control 6 px. Card 8 px. Launcher window 12 px. Chip full.

## 7. Shadow
`none` by default. `card`: 1px border plus `0 1px 2px` at 5% black. `overlay` (launcher, dialogs): `0 8px 30px` at 12% black.

## 8. Layout
App shell: a left sidebar (240 px, `--sidebar-w`) and one content column, max width 960 px. Under 800 px the sidebar becomes a top menu. The landing page (`site/`) uses the same tokens and a 1080 px page width. Photo grid: square cells, 160 px minimum, 8 px gap. Launcher: 640 px wide, results below the box.

## 9. Component rules
- Button: primary is a filled pill in `text` on `bg` (black on light, white on dark; the landing page uses the same); secondary has a `border-strong` outline; destructive uses `danger` text and a typed confirmation.
- Card: 1px `border`, window radius (12 px) in the app and 20 px on the landing page, no shadow stack, 16 px padding.
- Nav item: pill (full radius); the current page has a `surface` fill and a 1px `border`.
- Focus ring on every control: 2px `accent` outline, 2px offset.
- Source lines and ids: Geist Mono, 12 px.
- Icons: inline SVG only. No icon font. Motion only answers an action (theme change, copy confirm, menu open), 150 ms, none under `prefers-reduced-motion`.

## 10. States (loading, empty, error)
- Loading: skeleton in `bg-subtle`. No spinner. No motion under `prefers-reduced-motion`.
- Empty: the reason in plain words and one next action.
- Error: `danger` text with an icon and a text label.

## 11. Sensitive content (blur, reveal, masked text)
- Blurred photo: 24 px blur plus a "Sensitive" chip in `sensitive`.
- Masked number: Geist Mono, shown as `XXXX XXXX 1234`.
- Reveal: a chip with a 5-minute countdown. When the token ends, the photo blurs again.

## 12. Landing page (`site/`)
Static HTML and CSS, no build. Same tokens (`site/assets/tokens.css` is generated) and same theme key (`pp-theme`) as the app. Layout follows the owner's reference (cakecapital.com): floating white pill nav, full-width sky hero with a centred headline, an app window and phone overlapping the hero, bento cards, a dark card, code blocks. The hero sky is artwork: `#34426a`, `#7a5f86`, `#e5917b`, `#f6cfa4` (values in `site.css`). Sample photos are gradients, labelled as sample data. Setup steps are numbered because they are a real sequence. Download cards state the truth: Windows from source, Android and Mac coming soon.

## 13. Glass (floating layers)
Design language: Apple Human Interface Guidelines (Liquid Glass) principles. No Apple assets, logos or font files. Content comes first. Glass is used only on floating layers that sit above content: the wizard card and stepper, the top bar, dialogs and the launcher window. Dense data (tables, forms inside cards, text blocks) stays flat on `surface`.

Why these values:
- `glass-blur` 20px: enough to soften content behind a layer, not enough to hide its shape.
- `glass-saturate` 160%: keeps the backdrop colour alive through the blur (depth through translucency).
- `glass-tint` 50%: chosen for margin. The worst pair is 4.98 against 4.5. A 30% tint also passes, but the worst pair drops to 4.67.
- `glass-specular` 50% light, 8% dark: a soft light sheen at the top edge. Dark needs much less, or the muted text loses contrast.
- `glass-edge` and `glass-edge-alpha`: a 1px light top edge (`inset 0 1px 0`). Light needs more alpha to show on a white surface.
- `glass-blob` 12%: strength of the accent and `sensitive` colour blobs in the wizard backdrop.
- Radius: floating cards use `--radius-window` (12 px, concentric with the launcher window). The flush top bar has no radius. Chips use `--radius-chip`.
- Shadow: `--shadow-overlay` (existing token). No animation (section 9).

Values (generated into `tokens.css` by `scripts/gen_tokens.py`; `=` means the same value as Light):

| Token | Light | Dark |
|---|---|---|
| `glass-blur` | 20px | = |
| `glass-saturate` | 160% | = |
| `glass-tint` | 50% | = |
| `glass-specular` | 50% | 8% |
| `glass-edge` | #ffffff | = |
| `glass-edge-alpha` | 90% | 14% |
| `glass-blob` | 12% | = |

Contrast on glass (WCAG AA needs 4.5). Worst case: the glass colour over the wizard backdrop (`--color-bg` with accent and `sensitive` blobs at `glass-blob`), with the tint and the specular sheen applied. Computed with a python script (sRGB composite, WCAG relative luminance):

| Pair | Theme | Worst glass colour | Ratio |
|---|---|---|---|
| `--color-text` | light | #f4f5fc | 16.52 |
| `--color-text-muted` | light | #f4f5fc | 5.29 |
| `--color-text` | dark | #30313c | 10.99 |
| `--color-text-muted` | dark | #30313c | 4.98 |

Fallbacks (`static/glass.css`):
- `prefers-reduced-transparency: reduce` or `prefers-contrast: more`: opaque `surface`, 1px `border-strong`, no blur, no sheen, no backdrop blobs.
- Browser without `backdrop-filter` (and without `-webkit-backdrop-filter`): the same opaque fallback.
- Buttons and inputs inside glass keep their flat styles and focus ring.
- Text on glass is `text` or `text-muted` only; `sensitive` and `accent` never mark glass.
