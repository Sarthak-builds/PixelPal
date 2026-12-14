import re
from pathlib import Path

from scripts.gen_tokens import DESIGN, OUT, is_current, render, render_ts, write_outputs

MOBILE_TS = Path("mobile") / "src" / "shared" / "theme" / "tokens.ts"


def _design() -> str:
    return DESIGN.read_text(encoding="utf-8")


def _ts_object(ts: str, name: str) -> dict[str, str]:
    m = re.search(rf"export const {name} = \{{(.*?)\}} as const;", ts, re.S)
    assert m, f"missing object {name}"
    return dict(re.findall(r"(\w+): '?([^',\n]+)'?,", m.group(1)))


def _css_block(css: str, dark: bool) -> str:
    light, _, dark_part = css.partition("@media (prefers-color-scheme: dark)")
    return dark_part if dark else light


def _css_vars(block: str, prefix: str) -> dict[str, str]:
    return dict(re.findall(rf"--{prefix}-([\w-]+): ([^;]+);", block))


def _kebab(camel: str) -> str:
    return re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), camel)


def _px(rem: str) -> int:
    return round(float(rem.removesuffix("rem")) * 16)


def test_tokens_ts_has_same_values_as_css_when_generated_from_design() -> None:
    text = _design()
    ts = render_ts(text)
    css = render(text)

    for name, dark in (("lightColors", False), ("darkColors", True)):
        css_colours = _css_vars(_css_block(css, dark), "color")
        ts_colours = {_kebab(k): v for k, v in _ts_object(ts, name).items()}
        assert ts_colours == css_colours

    css_space = _css_vars(_css_block(css, dark=False), "space")
    ts_space = _ts_object(ts, "spacing")
    assert {k: int(v) for k, v in ts_space.items()} == {k: _px(v) for k, v in css_space.items()}


def test_check_fails_when_tokens_ts_is_missing_or_changed(tmp_path: Path) -> None:
    text = _design()
    css_out = tmp_path / "tokens.css"
    ts_out = tmp_path / MOBILE_TS
    write_outputs(text, css_out, ts_out)
    assert is_current(text, css_out, ts_out)

    ts_out.unlink()
    assert not is_current(text, css_out, ts_out)

    write_outputs(text, css_out, ts_out)
    ts_out.write_text("// hand edit\n", encoding="utf-8")
    assert not is_current(text, css_out, ts_out)


def test_css_output_is_unchanged_when_rendered_from_design() -> None:
    assert render(_design()) == OUT.read_text(encoding="utf-8")
