"""The wizard's settings file (spec 12): `config.toml` in the app data folder.

`Settings` reads it after the environment, so a person who sets `PP_*` variables keeps control and
the wizard stays the one writer of this file. One source of truth: the file holds only values that
`Settings` already knows; it never repeats a default.
"""

import os
import re
from collections.abc import Mapping, Sequence
from pathlib import Path

CONFIG_ENV = "PP_CONFIG_PATH"
SETUP_TABLE = "setup"
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")

TomlValue = str | int | float | bool | Sequence[str]


def default_config_path() -> Path:
    """`PP_CONFIG_PATH`, else `%LOCALAPPDATA%/PixelPal/config.toml`. Read at call time for tests."""
    explicit = os.environ.get(CONFIG_ENV)
    if explicit:
        return Path(explicit)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "PixelPal" / "config.toml"


def _quote(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("\n", "\n").replace("\r", "\r").replace("\t", "\t")
    return f'"{escaped}"'


def _value(value: TomlValue) -> str:
    if isinstance(value, bool):  # before int: bool is an int in Python
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return _quote(value)
    return "[" + ", ".join(_quote(item) for item in value) + "]"


def _key(name: str) -> str:
    if not _BARE_KEY.fullmatch(name):
        raise ValueError("a settings key may hold only letters, digits, '_' and '-'")
    return name


def render(values: Mapping[str, TomlValue], setup: Mapping[str, TomlValue] | None = None) -> str:
    """TOML text for flat settings plus an optional `[setup]` table. Keys are checked."""
    lines = [f"{_key(name)} = {_value(value)}" for name, value in sorted(values.items())]
    if setup:
        lines += ["", f"[{SETUP_TABLE}]"]
        lines += [f"{_key(name)} = {_value(value)}" for name, value in sorted(setup.items())]
    return "\n".join(lines) + "\n"


def write_config(
    path: Path, values: Mapping[str, TomlValue], setup: Mapping[str, TomlValue] | None = None
) -> None:
    """Write the file in one step: a temp file in the same folder, then a rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(render(values, setup), encoding="utf-8", newline="\n")
    os.replace(temp, path)
