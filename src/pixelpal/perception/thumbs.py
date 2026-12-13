"""Make a 256 px JPEG thumbnail from the bytes of a photo (ADR 0007).

Pure: bytes in, bytes out. The thumbnail is built from pixels only and saved without EXIF, so it
holds no GPS. HEIC opens through pillow-heif.
"""

import io

from PIL import Image, ImageFilter, ImageOps
from pillow_heif import register_heif_opener

THUMB_SIZE = 256
DEFAULT_BLUR_RADIUS = 12.0  # same start value as `Settings.thumb_blur_radius`

register_heif_opener()


def make_thumbnail(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as image:
        # Apply the camera rotation to the pixels first: the EXIF tag is not kept.
        upright = ImageOps.exif_transpose(image).convert("RGB")
    upright.thumbnail((THUMB_SIZE, THUMB_SIZE))
    out = io.BytesIO()
    upright.save(out, "JPEG", quality=80)  # no exif= argument: nothing is copied over
    return out.getvalue()


def blur_thumbnail(jpeg: bytes, radius: float) -> bytes:
    """A blurred copy of a thumbnail for the sensitive tier (ADR 0015). Pure; no EXIF is written.

    Blurring a blurred thumbnail again only blurs it more, so callers track which one they hold.
    """
    with Image.open(io.BytesIO(jpeg)) as image:
        blurred = image.convert("RGB").filter(ImageFilter.GaussianBlur(radius))
    out = io.BytesIO()
    blurred.save(out, "JPEG", quality=80)
    return out.getvalue()
