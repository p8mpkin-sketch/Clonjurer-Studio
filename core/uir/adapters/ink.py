"""OCR line geometry for coarse single-screen layouts."""

from functools import lru_cache

import numpy as np
from PIL import ImageFont


@lru_cache(maxsize=2)
def _font(bold):
    for name in (
        ("Arial Bold.ttf", "LiberationSans-Bold.ttf")
        if bold
        else ("Arial.ttf", "LiberationSans-Regular.ttf")
    ):
        try:
            return ImageFont.truetype(name, 100)
        except OSError:
            continue


def measure_line(pixels, bounds, text, foreground):
    """Fit the ink, not the detector's padded rectangle. Keep actual editable text."""
    x, y, r, b = bounds
    h, w = pixels.shape[:2]
    if not text.isascii() or len(text) > 90 or b - y < 10:
        return
    try:
        import cv2
    except ImportError:
        return
    bold = b - y >= 30
    font = _font(bold)
    if not font:
        return
    margin = max(3, round((b - y) * 0.14))
    left, top = max(0, x - margin), max(0, y - margin)
    crop = pixels[top : min(h, b + margin), left : min(w, r + margin)]
    mask = np.max(np.abs(crop.astype(np.int16) - foreground), axis=2) < 68
    stats = cv2.connectedComponentsWithStats(mask.astype("uint8"))[2][1:]
    parts = [
        (a + left, t + top, a + left + width, t + top + height)
        for a, t, width, height, area in stats.tolist()
        if x <= left + a + width / 2 < r
        and y <= top + t + height / 2 < b
        and area >= 3
        and height <= (b - y) * 1.22
    ]
    if not parts:
        return
    a, t, c, d = zip(*parts)
    x0, y0, x1, y1 = min(a), min(t), max(c), max(d)
    if x1 - x0 < (r - x) * 0.65 or y1 - y0 < (b - y) * 0.4:
        return
    ink = font.getmask(text).getbbox()
    if not ink:
        return
    size = round(100 * (y1 - y0) / (ink[3] - ink[1]))
    tracking = (x1 - x0 - (ink[2] - ink[0]) * size / 100) / max(1, len(text) - 1)
    if not 7 <= size <= (b - y) * 1.55 or abs(tracking) > size * 0.16:
        return
    # CSS centres the em, with the baseline approximately .35em below centre.
    ascent = font.getmetrics()[0] - font.getbbox(text)[1] - ink[1]
    baseline = y0 + ascent * size / 100
    line = round(size * 1.21)
    new_y = round(baseline - 0.35 * size - line / 2)
    new_x = max(0, round(x0 - ink[0] * size / 100))
    return (
        new_x,
        new_y,
        min(w - new_x, x1 - new_x + size // 3),
        line,
        size,
        round(tracking, 2),
    )


def background_bands(pixels, base):
    """A small palette of broad CSS colour stops for low-contrast shaded backgrounds."""
    h, w = pixels.shape[:2]
    if min(h, w) < 250:
        return
    sample = pixels[::3, ::3].astype(np.int16)
    close = np.max(np.abs(sample - base), axis=2) < 54
    if close.mean() < 0.36 or np.std(sample[close], axis=0).max() < 4:
        return
    layers = []
    for i, band in enumerate(np.array_split(sample, 12)):
        stops = []
        for block in np.array_split(band, 18, axis=1):
            colors = block[np.max(np.abs(block - base), axis=2) < 54]
            c = np.median(colors, axis=0) if len(colors) > 6 else base
            stops.append("#" + "".join(f"{int(channel):02x}" for channel in c))
        layers.append(
            f"linear-gradient(90deg,{','.join(stops)}) 0 {round(i * h / 12)}px/100% {round((i + 1) * h / 12) - round(i * h / 12) + 1}px no-repeat"
        )
    return ",".join(layers)


def pill(pixels, bounds, base):
    """Recognise a contrasting solid, rounded container around a short label."""
    x, y, r, b = bounds
    if not 9 <= b - y <= 44 or r - x > 420:
        return
    pad = (b - y) * 4
    l, t = max(0, x - pad), max(0, y - pad // 2)
    crop = pixels[t : b + pad // 2, l : r + pad].astype(np.int16)
    close = np.abs(crop - base).max(axis=2) < 18
    rows = np.where(close[:, x - l : r - l].mean(axis=1) > 0.58)[0]
    if not len(rows) or not 1.4 * (b - y) < np.ptp(rows) < 3.8 * (b - y):
        return
    top, bot = rows[0], rows[-1] + 1
    cols = np.where(close[top:bot].mean(axis=0) > 0.45)[0]
    if not len(cols) or not (cols[0] + l < x and cols[-1] + l > r):
        return
    a, c = cols[0], cols[-1] + 1
    if (
        0 in (a, top)
        or bot == close.shape[0]
        or c == close.shape[1]
        or close[top:bot, a:c].mean() < 0.67
    ):
        return
    return int(l + a), int(t + top), int(c - a), int(bot - top)
