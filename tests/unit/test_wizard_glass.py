"""Glass (floating layers): generated tokens, CSS fallbacks, AA contrast table."""

from __future__ import annotations

import re
from pathlib import Path

from scripts import gen_tokens

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "context" / "design.md"
GLASS_CSS = ROOT / "src" / "pixelpal" / "api" / "static" / "glass.css"
SETUP_BASE = ROOT / "src" / "pixelpal" / "api" / "templates" / "setup_base.html"
BASE = ROOT / "src" / "pixelpal" / "api" / "templates" / "base.html"

_CONTRAST = re.compile(
    r"^\|\s*`(--color-text(?:-muted)?)`\s*\|\s*(light|dark)\s*\|\s*(#[0-9a-fA-F]{6})\s*\|\s*([0-9.]+)\s*\|\s*$"
)


def _design() -> str:
    return DESIGN.read_text(encoding="utf-8")


def test_glass_values_are_generated_from_design_md() -> None:
    text = _design()
    css = gen_tokens.render(text)
    rows = gen_tokens.parse_glass(text)
    assert rows, "section 13 has no glass value rows"
    for name, light, dark in rows:
        assert f"--{name}: {light};" in css
        if dark != "=":
            assert f"--{name}: {dark};" in css.split("prefers-color-scheme: dark")[1]


def test_generator_check_covers_glass_values() -> None:
    text = _design()
    changed = text.replace("| `glass-blur` | 20px", "| `glass-blur` | 24px", 1)
    assert changed != text
    assert gen_tokens.render(changed) != gen_tokens.render(text)


def test_glass_css_has_reduced_transparency_and_contrast_fallbacks() -> None:
    css = GLASS_CSS.read_text(encoding="utf-8")
    assert "@media (prefers-reduced-transparency: reduce)" in css
    assert "prefers-contrast: more" in css
    assert (
        "@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px)))"
        in css
    )
    assert css.count("var(--color-border-strong)") == 2


def test_glass_css_uses_only_tokens() -> None:
    css = GLASS_CSS.read_text(encoding="utf-8")
    assert "#" not in css
    assert not re.search(r"rgba?\(", css)


def test_glass_css_has_no_animation_when_loaded() -> None:
    css = GLASS_CSS.read_text(encoding="utf-8")
    assert "transition" not in css and "animation" not in css


def test_contrast_table_in_design_md_has_every_pair_at_or_above_4_5() -> None:
    rows = [m.groups() for line in _design().splitlines() if (m := _CONTRAST.match(line))]
    assert len(rows) == 4, "expected text and text-muted in light and dark"
    for _name, _theme, _bg, ratio in rows:
        assert float(ratio) >= 4.5


def test_setup_pages_load_glass_css_when_rendered() -> None:
    setup = SETUP_BASE.read_text(encoding="utf-8")
    assert "/static/glass.css" in setup and 'class="glass' in setup
