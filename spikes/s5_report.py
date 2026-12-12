"""S5 report: pass count and failing phrases (no assertions). Throwaway."""
from s5_dates import resolve
from test_s5_dates import BASE, GOLDEN

passed, failing = 0, []
for phrase, expected in GOLDEN:
    try:
        got = resolve(phrase, BASE)
    except Exception as exc:  # noqa: BLE001 - the report must list every failure, never crash
        got = f"ERR {type(exc).__name__}"
    if got == expected:
        passed += 1
    else:
        kind = "wrong-range" if got and expected and not isinstance(got, str) else (
            "missed" if got is None else "false-positive" if expected is None else "error")
        failing.append((phrase, kind))
print(f"S5 pass {passed}/{len(GOLDEN)}")
for phrase, kind in failing:
    print(f"S5 FAIL [{kind}] {phrase}")
