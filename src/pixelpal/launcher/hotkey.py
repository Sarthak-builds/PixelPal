"""Hotkey text to Windows modifier and key code. Pure; the OS call is in `listener.py`."""

from dataclasses import dataclass

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x1, 0x2, 0x4, 0x8
_MODIFIERS = {"alt": MOD_ALT, "ctrl": MOD_CONTROL, "control": MOD_CONTROL, "shift": MOD_SHIFT}
_NAMED_KEYS = {"space": 0x20, "enter": 0x0D, "tab": 0x09}


class HotkeyError(ValueError):
    pass


@dataclass(frozen=True)
class Hotkey:
    modifiers: int
    vk: int


def parse_hotkey(text: str) -> Hotkey:
    """Read `ctrl+shift+space` or `alt+shift+p`. At least one modifier and exactly one key."""
    parts = [p.strip().lower() for p in text.split("+") if p.strip()]
    if len(parts) < 2:
        raise HotkeyError(f"hotkey '{text}' needs a modifier and a key")
    *mods, key = parts
    modifiers = 0
    for mod in mods:
        if mod not in _MODIFIERS:
            raise HotkeyError(f"unknown modifier '{mod}'")
        modifiers |= _MODIFIERS[mod]
    if key in _NAMED_KEYS:
        return Hotkey(modifiers, _NAMED_KEYS[key])
    if len(key) == 1 and key.isalnum():
        return Hotkey(modifiers, ord(key.upper()))
    raise HotkeyError(f"unknown key '{key}'")
