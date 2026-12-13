"""PIN check for web routes. One place for the PIN outcomes and their texts (ADR 0015)."""

import sqlcipher3

from pixelpal.api.state import AppState
from pixelpal.security.pin import PinNotSetError, PinParams, verify_pin

PIN_ERRORS = {
    "not_set": ("No PIN is set. Run `pp pin set` first.", 409),
    "locked": ("Too many wrong tries. The PIN is locked for a while.", 423),
    "wrong": ("Wrong PIN.", 403),
}


async def check_pin(state: AppState, pin: str, route: str) -> str:
    """'ok', 'wrong', 'locked' or 'not_set'. `verify_pin` audits every failure."""
    params = PinParams.from_settings(state.settings)

    def work(conn: sqlcipher3.Connection) -> str:
        try:
            result = verify_pin(
                conn, pin, state.clock(), params=params, hmac_key=state.hmac_key, route=route
            )
        except PinNotSetError:
            return "not_set"
        if result.ok:
            return "ok"
        return "locked" if result.locked_until else "wrong"

    return await state.run(work)
