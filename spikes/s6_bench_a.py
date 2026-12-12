"""S6 option A numbers: hotkey conflicts, time to show, focus. Throwaway. Keep keyboard free."""
import statistics
import time

from s6_launcher import HOTKEY_CANDIDATES, TkLauncher, can_register, press_hotkey

for hk in HOTKEY_CANDIDATES:
    print(f"HOTKEY {hk.name} free={can_register(hk)}", flush=True)

hotkey = next(h for h in HOTKEY_CANDIDATES if can_register(h))
t0 = time.perf_counter()
app = TkLauncher(hotkey, fetch_answer=lambda q: q)
app.start()
print(f"A cold_start_ms={(time.perf_counter() - t0) * 1000:.0f} hotkey={hotkey.name}", flush=True)
latencies, focused = [], 0
for _ in range(5):
    app.is_visible = False
    start = time.perf_counter()
    press_hotkey(hotkey)
    while not app.is_visible and time.perf_counter() - start < 3:
        time.sleep(0.001)
    latencies.append((time.perf_counter() - start) * 1000)
    focused += int(app.has_focus)
    time.sleep(0.3)
app.stop()
print(f"A press_to_visible_ms median={statistics.median(latencies):.0f} "
      f"max={max(latencies):.0f} focus={focused}/5", flush=True)
