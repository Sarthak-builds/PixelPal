"""Read and write the wizard's `config.toml` (spec 12). One writer for this file.

`values` are settings that `Settings` reads; `[setup]` holds wizard bookkeeping (the step).
"""

import tomllib
from pathlib import Path

from pixelpal.setup.config_file import SETUP_TABLE, TomlValue, write_config
from pixelpal.setup.state import Step, read_step


class SetupStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> dict[str, object]:
        try:
            return tomllib.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return {}

    def values(self) -> dict[str, TomlValue]:
        """Top-level settings (not the `[setup]` table)."""
        data = self._load()
        return {k: v for k, v in data.items() if k != SETUP_TABLE and _is_value(v)}  # type: ignore[misc]

    def update(self, **changes: TomlValue) -> None:
        """Merge settings into the file. The step stays as it is."""
        merged = {**self.values(), **changes}
        step = self.step()
        write_config(self.path, merged, {"step": step.value} if step else None)

    def step(self) -> Step | None:
        return read_step(self.path)

    def set_step(self, step: Step) -> None:
        write_config(self.path, self.values(), {"step": step.value})


def _is_value(value: object) -> bool:
    if isinstance(value, bool | int | float | str):
        return True
    return isinstance(value, list) and all(isinstance(item, str) for item in value)
