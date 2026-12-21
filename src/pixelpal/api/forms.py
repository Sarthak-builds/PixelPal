"""Read an urlencoded form body. No multipart dependency: HTMX posts urlencoded forms."""

from urllib.parse import parse_qs

from fastapi import Request

MAX_BODY_BYTES = 64 * 1024


async def form_fields(request: Request) -> dict[str, str]:
    """First value of each field. Unknown or empty bodies give an empty dict."""
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return {}
    parsed = parse_qs(body.decode("utf-8", errors="replace"))
    return {key: values[0] for key, values in parsed.items() if values}


async def form_lists(request: Request) -> dict[str, list[str]]:
    """All values of each field (checkbox groups). Same limits as `form_fields`."""
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return {}
    return parse_qs(body.decode("utf-8", errors="replace"))
