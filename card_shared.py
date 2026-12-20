"""Shared helpers for the PNG share cards (MacroTrack hour card and LiftTrack workout card)."""

import io
import os

from PIL import Image, ImageDraw, ImageFont

CARD_COLORS = {
    "bg": "#0B0F14",
    "border": "#232D38",
    "lime": "#A3FF5F",
    "text": "#F5F7FA",
    "muted": "#8995A3",
    "protein": "#38BDF8",
    "carbs": "#FBBF24",
    "fat": "#F472B6",
}

CARD_W, CARD_H = 1080, 1350

_DISPLAY_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
_BODY_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_font_cache = {}

def _font(paths: list[str], size: int):
    key = (tuple(paths), size)
    if key not in _font_cache:
        for path in paths:
            if os.path.exists(path):
                try:
                    _font_cache[key] = ImageFont.truetype(path, size)
                    return _font_cache[key]
                except Exception:
                    continue
        try:
            _font_cache[key] = ImageFont.load_default(size=size)
        except TypeError:
            _font_cache[key] = ImageFont.load_default()
    return _font_cache[key]

def display_font(size: int):
    return _font(_DISPLAY_FONTS, size)

def body_font(size: int):
    return _font(_BODY_FONTS, size)

def fmt_num(value) -> str:
    """Format a number without a trailing .0 (340.0 -> '340', 12.5 -> '12.5')."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f.is_integer() else str(round(f, 1))

def new_card() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (CARD_W, CARD_H), CARD_COLORS["bg"])
    return img, ImageDraw.Draw(img)

def draw_brand(d: ImageDraw.ImageDraw) -> None:
    """PRFORM wordmark at the top-left of a card."""
    d.text((72, 76), "PR", font=display_font(76), fill=CARD_COLORS["text"])
    pr_w = d.textlength("PR", font=display_font(76))
    d.text((72 + pr_w, 76), "FORM", font=display_font(76), fill=CARD_COLORS["lime"])

def draw_date(d: ImageDraw.ImageDraw, date: str, y: int = 180) -> None:
    d.text((72, y), date, font=body_font(42), fill=CARD_COLORS["muted"])

def draw_ring(d: ImageDraw.ImageDraw, items: list[tuple[str, float, str]],
              cx: int, cy: int, radius: int, width: int) -> None:
    """Draw a donut chart. items = [(label, value, color)], proportional to value."""
    total = sum(v for _, v, _ in items)
    start = -90.0
    for _, value, color in items:
        angle = (value / total) * 360.0 if total > 0 else 0.0
        if angle > 0:
            d.arc(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                start=start, end=start + angle,
                fill=color, width=width,
            )
        start += angle

def to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
