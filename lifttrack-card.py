import card_shared as shared

# mirrors TARGET_COLORS in static/app.js
TARGET_COLORS = {
    "chest": "#38BDF8",
    "lats": "#A3FF5F",
    "traps": "#FBBF24",
    "front delt": "#F472B6",
    "side delt": "#FB7185",
    "rear delt": "#F97316",
    "biceps": "#22D3EE",
    "triceps": "#818CF8",
    "forearms": "#C084FC",
    "abs": "#FDE047",
    "quads": "#34D399",
    "hamstrings": "#A78BFA",
    "glutes": "#F9A8D4",
    "adductors": "#4ADE80",
    "calves": "#2DD4BF",
    "full body": "#94A3B8",
    "other": "#64748B",
}

_OTHER = "other"
_MAX_LEGEND_CELLS = 6


def aggregate_by_target(exercises: list[dict]) -> list[tuple[str, float]]:
    """Group per-exercise volumes by muscle group (same logic as the UI ring)."""
    by_target = {}
    for e in exercises:
        target = e.get("target") or _OTHER
        by_target[target] = round(by_target.get(target, 0) + float(e.get("volume") or 0), 1)
    return sorted(by_target.items(), key=lambda kv: kv[1], reverse=True)


def render_workout_card(date: str, summary: dict) -> bytes:
    """Render the workout share card (1080x1350 PNG): volume ring per muscle group.

    Mirrors the layout of the MacroTrack hour card (same brand, date, big number,
    ring and legend positions) so both exports stay visually consistent.
    """
    W, H = shared.CARD_W, shared.CARD_H
    img, d = shared.new_card()
    display = shared.display_font
    body = shared.body_font

    entries = aggregate_by_target(summary.get("exercises") or [])
    total = round(sum(v for _, v in entries), 1)
    sets = summary.get("sets") or 0

    # brand + date + title (same positions as the hour card)
    shared.draw_brand(d)
    shared.draw_date(d, date)
    d.text((72, 240), "WORKOUT", font=display(150), fill=shared.CARD_COLORS["text"])

    sets_text = f"{sets} SETS"
    sets_w = d.textlength(sets_text, font=display(60))
    d.text((W - 72 - sets_w, 300), sets_text, font=display(60), fill=shared.CARD_COLORS["muted"])

    d.line([(72, 445), (W - 72, 445)], fill=shared.CARD_COLORS["border"], width=2)

    # total volume + label (same positions as kcal + KCAL)
    vol_text = shared.fmt_num(total)
    d.text((72, 470), vol_text, font=display(200), fill=shared.CARD_COLORS["text"])
    vol_w = d.textlength(vol_text, font=display(200))
    d.text((92 + vol_w, 596), "KG VOLUME", font=display(60), fill=shared.CARD_COLORS["lime"])

    # ring (same position and radius as the hour card donut)
    ring_items = [(target, vol, TARGET_COLORS.get(target, TARGET_COLORS[_OTHER]))
                  for target, vol in entries]
    shared.draw_ring(d, ring_items, cx=W // 2, cy=945, radius=195, width=80)

    # legend: 2 columns x 3 rows (up to 6 groups), same y band as the hour card.
    # with more than 6 groups, the last cell summarizes the remaining ones
    slot = (W - 144) / 2
    if len(entries) > _MAX_LEGEND_CELLS:
        shown = entries[:_MAX_LEGEND_CELLS - 1]
        extra = f"+{len(entries) - (_MAX_LEGEND_CELLS - 1)} more groups"
    else:
        shown = entries[:_MAX_LEGEND_CELLS]
        extra = None
    for i, (target, vol) in enumerate(shown):
        col, row = i % 2, i // 2
        lx = 72 + col * slot
        ly = 1196 + row * 44
        color = TARGET_COLORS.get(target, TARGET_COLORS[_OTHER])
        pct = round((vol / total) * 100) if total > 0 else 0
        d.ellipse([lx, ly + 2, lx + 26, ly + 28], fill=color)
        name_w = d.textlength(target, font=display(32))
        d.text((lx + 38, ly), target, font=display(32), fill=shared.CARD_COLORS["text"])
        value = f"{shared.fmt_num(vol)} kg · {pct}%"
        d.text((lx + 48 + name_w, ly + 2), value, font=body(26), fill=shared.CARD_COLORS["muted"])
    if extra:
        lx = 72 + (_MAX_LEGEND_CELLS - 1) % 2 * slot
        ly = 1196 + (_MAX_LEGEND_CELLS - 1) // 2 * 44
        d.text((lx + 38, ly), extra, font=body(26), fill=shared.CARD_COLORS["muted"])

    return shared.to_png(img)


##################################
#Testing
##################################

if __name__ == "__main__":
    summary = {
        "sets": 12,
        "exercises": [
            {"name": "Bench press", "target": "chest", "volume": 2400.0},
            {"name": "Row", "target": "lats", "volume": 1800.0},
            {"name": "Squat", "target": "quads", "volume": 3200.0},
            {"name": "Curl", "target": "biceps", "volume": 900.0},
        ],
    }
    data = render_workout_card("19-12-2026", summary)
    with open("workout_card_test.png", "wb") as f:
        f.write(data)
    print(f"card written ({len(data)} bytes)")
