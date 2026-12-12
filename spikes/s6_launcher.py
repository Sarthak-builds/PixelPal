"""Spike S6, option A: tkinter window + ctypes RegisterHotKey. Throwaway; Windows only.

Threads: a hotkey thread owns RegisterHotKey and its message loop; a GUI thread owns
all tkinter calls. They talk through a queue, so tkinter is never touched from two threads.
"""
import ctypes
import gc
import queue
import threading
import tkinter as tk
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass
from types import SimpleNamespace

user32 = ctypes.windll.user32  # type: ignore[attr-defined]

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x4000
WM_HOTKEY, WM_QUIT, KEYEVENTF_KEYUP = 0x0312, 0x0012, 0x2
_MOD_TO_VK = {MOD_CONTROL: 0x11, MOD_ALT: 0x12, MOD_SHIFT: 0x10}


@dataclass(frozen=True)
class Hotkey:
    name: str
    modifiers: int
    vk: int


HOTKEY_CANDIDATES = [
    Hotkey("Ctrl+Alt+Space", MOD_CONTROL | MOD_ALT, 0x20),
    Hotkey("Ctrl+Shift+Space", MOD_CONTROL | MOD_SHIFT, 0x20),
    Hotkey("Alt+Shift+P", MOD_ALT | MOD_SHIFT, 0x50),
]


def can_register(hotkey: Hotkey, hotkey_id: int = 0x5050) -> bool:
    """True if no other program owns this key combination right now."""
    ok = bool(user32.RegisterHotKey(None, hotkey_id, hotkey.modifiers | MOD_NOREPEAT, hotkey.vk))
    if ok:
        user32.UnregisterHotKey(None, hotkey_id)
    return ok


def press_hotkey(hotkey: Hotkey) -> None:
    """Inject real key presses. The desktop must be free while this runs."""
    mods = [vk for bit, vk in _MOD_TO_VK.items() if hotkey.modifiers & bit]
    for vk in mods:
        user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(hotkey.vk, 0, 0, 0)
    user32.keybd_event(hotkey.vk, 0, KEYEVENTF_KEYUP, 0)
    for vk in reversed(mods):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


class TkLauncher:
    def __init__(self, hotkey: Hotkey, fetch_answer: Callable[[str], str]) -> None:
        self.hotkey = hotkey
        self._fetch_answer = fetch_answer
        self._commands: queue.Queue[tuple[str, str]] = queue.Queue()
        self._ready = threading.Event()
        self._hotkey_ready = threading.Event()
        self._listener_thread_id = 0
        self.registered = False
        self.is_visible = False
        self.has_focus = False
        self.answer_text = ""
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        for target in (self._gui_loop, self._hotkey_loop):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            self._threads.append(thread)
        self._ready.wait(5)
        self._hotkey_ready.wait(5)

    def stop(self) -> None:
        self._commands.put(("quit", ""))
        if self._listener_thread_id:
            user32.PostThreadMessageW(self._listener_thread_id, WM_QUIT, 0, 0)
        for thread in self._threads:
            thread.join(timeout=3)

    def submit(self, question: str) -> None:
        self._commands.put(("submit", question))

    def _hotkey_loop(self) -> None:
        self._listener_thread_id = ctypes.windll.kernel32.GetCurrentThreadId()  # type: ignore[attr-defined]
        self.registered = bool(
            user32.RegisterHotKey(None, 1, self.hotkey.modifiers | MOD_NOREPEAT, self.hotkey.vk)
        )
        self._hotkey_ready.set()
        msg = wintypes.MSG()
        while self.registered and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self._commands.put(("show", ""))
        if self.registered:
            user32.UnregisterHotKey(None, 1)

    def _gui_loop(self) -> None:
        ui = SimpleNamespace(root=tk.Tk(), entry=None, label=None)
        ui.root.withdraw()
        ui.root.overrideredirect(True)
        ui.root.attributes("-topmost", True)
        ui.root.geometry("560x120+400+200")
        ui.entry = tk.Entry(ui.root, font=("Segoe UI", 16))
        ui.entry.pack(fill="x", padx=10, pady=10)
        ui.label = tk.Label(ui.root, text="", font=("Segoe UI", 12), anchor="w")
        ui.label.pack(fill="x", padx=10)
        self._ready.set()

        def pump() -> None:
            try:
                while True:
                    command, arg = self._commands.get_nowait()
                    if command == "quit":
                        ui.root.destroy()
                        return
                    if command == "show":
                        self._show(ui)
                    elif command == "submit":
                        self.answer_text = self._fetch_answer(arg)
                        ui.label.config(text=self.answer_text)
            except queue.Empty:
                pass
            ui.root.after(10, pump)

        ui.root.after(10, pump)
        ui.root.mainloop()
        # Free tkinter objects in this thread, or Tcl complains at interpreter exit.
        ui.root = ui.entry = ui.label = None
        gc.collect()

    def _show(self, ui: SimpleNamespace) -> None:
        ui.root.deiconify()
        ui.root.lift()
        ui.entry.focus_force()
        ui.root.update_idletasks()
        self.is_visible = True
        window = ui.root.winfo_id()
        self.has_focus = user32.GetForegroundWindow() in (window, user32.GetParent(window))
