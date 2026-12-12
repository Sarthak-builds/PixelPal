# S6 results: floating launcher on Windows

Run date: 2026-12-13. Windows 11, Python 3.12, Edge WebView2 runtime 157.0.4341.60.
Scripts: `s6_launcher.py` (option A), `test_s6_launcher.py` (2 tests, pass), `s6_bench_a.py`, `s6_bench_b.py`.
The tests and benchmarks press real keys (`keybd_event`), so the desktop must stay free while they run.

## Hotkeys (does another program own the key combination?)

| Hotkey | Free on this machine |
|---|---|
| Ctrl+Alt+Space | **no, already taken** by another program |
| Ctrl+Shift+Space | yes |
| Alt+Shift+P | yes |

The owner of Ctrl+Alt+Space was not identified. Other machines may differ, so the hotkey must be a setting, and the launcher must report a conflict.

## Options (5 trials each, one machine)

| Measure | A: `tkinter` + `ctypes` `RegisterHotKey` | B: `pywebview` (WebView2) + `RegisterHotKey` |
|---|---|---|
| New dependency | none | `pywebview` 6.2.1 (adds `pythonnet`, `clr-loader`, `bottle`, `proxy-tools`) |
| Cold start | 145 ms | 3165 ms |
| Hotkey press to visible window | median 17 ms, max 24 ms | median 5 ms, max 117 ms |
| Window got keyboard focus | 4 of 5 | 5 of 5 |
| Shows our HTML answer card | **no** (plain `tkinter` widgets) | **yes** (WebView2 renders HTML) |

**The two options are not measured the same way.** A's "visible" and "focus" are flags set by the app; B's are `IsWindowVisible` and `GetForegroundWindow`. B also reuses a window that was hidden, not created. So A's 17 ms and B's 5 ms are **not comparable**, and five trials are too few. Option B's page content may also render after the window is visible. Not measured.

## Tests (option A)
- `test_hotkey_opens_window_when_pressed`: pass. A real key press opens the window.
- `test_window_shows_answer_when_api_returns_result`: pass, with a fake answer function (a fake, not a mock).
- Fix found on the way: `tkinter` objects must be freed in the GUI thread, or Tcl prints `Tcl_AsyncDelete: async handler deleted by the wrong thread`.

## Findings (facts, for the ADR)
- ADR 0015 says the launcher and the browser load the same HTML. Only option B can do that. Its cost is a 3.2 s cold start, so the launcher must start at login and stay hidden, not start on each press.
- Option A alone gives a fast window but cannot show the answer card as designed.
- A global hotkey needs its own thread with a message loop. Only one thread may touch the GUI.
- Focus is not guaranteed with option A (4 of 5). With B it held 5 of 5 here. Five trials are too few to call it reliable.

## What this does not prove (still open)
- Behaviour on other machines, other keyboard layouts, and a second monitor.
- Whether B's content renders before the user types.
- Memory use of a hidden WebView2 window left running all day.
- Option B as a pytest test (only measured by script).
- Mac and Linux (out of scope until a post-MVP phase).
- Lint: `ruff check spikes` passes. mypy not run.

## ADR draft (for the owner to finalise in task 0.7)
Decision for ADR 0015: use option B (`pywebview`) because only it can show the same HTML as the browser UI (not because of speed: the timings are not comparable). Run it at login, hidden, to avoid the 3 s start. Make the hotkey a setting. Default to Ctrl+Shift+Space, since Ctrl+Alt+Space is taken here. Keep option A as the zero-dependency fallback if WebView2 is missing. `pywebview` needs the owner's final approval as a product dependency.
