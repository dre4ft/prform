import card_shared as shared


def render_hour_card(date: str, hour: str, totals: dict) -> bytes:
    """Render the hourly share card (1080x1350 PNG) and return the PNG bytes."""
    W, H = shared.CARD_W, shared.CARD_H
    img, d = shared.new_card()

    display = shared.display_font
    body = shared.body_font

    # brand
    shared.draw_brand(d)

    # date
    shared.draw_date(d, date)

    # hour
    d.text((72, 240), f"{int(hour):02d}:00", font=display(150), fill=shared.CARD_COLORS["text"])

    # separator
    d.line([(72, 445), (W - 72, 445)], fill=shared.CARD_COLORS["border"], width=2)

    # kcal
    kcal_text = shared.fmt_num(totals["kcal"])
    d.text((72, 470), kcal_text, font=display(200), fill=shared.CARD_COLORS["text"])
    kcal_w = d.textlength(kcal_text, font=display(200))
    d.text((92 + kcal_w, 596), "KCAL", font=display(60), fill=shared.CARD_COLORS["lime"])

    # donut (y 710..1180, x 305..775)
    items = [
        ("PROTEIN", totals["protein"], shared.CARD_COLORS["protein"]),
        ("CARBS", totals["carbs"], shared.CARD_COLORS["carbs"]),
        ("FAT", totals["fat"], shared.CARD_COLORS["fat"]),
    ]
    total_g = sum(v for _, v, _ in items)
    shared.draw_ring(d, items, cx=W // 2, cy=945, radius=195, width=80)

    # legend (y 1196..1292)
    slot = (W - 144) / 3
    for i, (label, grams, color) in enumerate(items):
        lx = 72 + i * slot
        pct = round((grams / total_g) * 100) if total_g > 0 else 0
        d.ellipse([lx, 1210, lx + 32, 1242], fill=color)
        d.text((lx + 46, 1196), label, font=display(46), fill=shared.CARD_COLORS["text"])
        d.text((lx + 46, 1250), f"{shared.fmt_num(grams)}g · {pct}%", font=body(36), fill=shared.CARD_COLORS["muted"])

    return shared.to_png(img)


##################################
#Testing
##################################

if __name__ == "__main__":
    data = render_hour_card("19-12-2026", "14", {"kcal": 680, "fat": 0, "protein": 22, "carbs": 160})
    with open("card_test.png", "wb") as f:
        f.write(data)
    print(f"card written ({len(data)} bytes)")
