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

_DISPLAY_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
_BODY_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

def _font(paths: list[str], size: int):
    for path in paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()

def render_hour_card(date: str, hour: str, totals: dict) -> bytes:
    """Render the hourly share card (1080x1350 PNG) and return the PNG bytes."""
    W, H = 1080, 1350
    img = Image.new("RGB", (W, H), CARD_COLORS["bg"])
    d = ImageDraw.Draw(img)

    display = lambda s: _font(_DISPLAY_FONTS, s)
    body = lambda s: _font(_BODY_FONTS, s)

    # brand
    d.text((72, 76), "PR", font=display(76), fill=CARD_COLORS["text"])
    pr_w = d.textlength("PR", font=display(76))
    d.text((72 + pr_w, 76), "FORM", font=display(76), fill=CARD_COLORS["lime"])

    # date
    d.text((72, 180), date, font=body(42), fill=CARD_COLORS["muted"])

    # hour
    d.text((72, 240), f"{int(hour):02d}:00", font=display(150), fill=CARD_COLORS["text"])

    # separator
    d.line([(72, 445), (W - 72, 445)], fill=CARD_COLORS["border"], width=2)

    # kcal
    d.text((72, 470), str(totals["kcal"]), font=display(200), fill=CARD_COLORS["text"])
    kcal_w = d.textlength(str(totals["kcal"]), font=display(200))
    d.text((92 + kcal_w, 596), "KCAL", font=display(60), fill=CARD_COLORS["lime"])

    # donut (y 710..1180, x 305..775)
    items = [
        ("PROTEIN", totals["protein"], CARD_COLORS["protein"]),
        ("CARBS", totals["carbs"], CARD_COLORS["carbs"]),
        ("FAT", totals["fat"], CARD_COLORS["fat"]),
    ]
    total_g = totals["protein"] + totals["carbs"] + totals["fat"]
    cx, cy, R = W // 2, 945, 195
    start = -90.0
    for _, grams, color in items:
        angle = (grams / total_g) * 360.0 if total_g > 0 else 0.0
        d.arc(
            [cx - R, cy - R, cx + R, cy + R],
            start=start, end=start + max(angle, 0.01),
            fill=color, width=80,
        )
        start += angle


    # legend (y 1196..1292)
    slot = (W - 144) / 3
    for i, (label, grams, color) in enumerate(items):
        lx = 72 + i * slot
        pct = round((grams / total_g) * 100) if total_g > 0 else 0
        d.ellipse([lx, 1210, lx + 32, 1242], fill=color)
        d.text((lx + 46, 1196), label, font=display(46), fill=CARD_COLORS["text"])
        d.text((lx + 46, 1250), f"{grams}g · {pct}%", font=body(36), fill=CARD_COLORS["muted"])

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


##################################
#Testing
##################################

if __name__ == "__main__":
    data = render_hour_card("19-12-2026", "14", {"kcal": 680, "fat": 0, "protein": 22, "carbs": 160})
    with open("card_test.png", "wb") as f:
        f.write(data)
    print(f"card written ({len(data)} bytes)")
