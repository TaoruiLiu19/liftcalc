"""Keep a snapshot of the selected chart family with the calculation."""
from bisect import bisect_left


def chart_interval(radii, lower, upper):
    """Indices of all ceiling bins consulted for this radius envelope."""
    return bisect_left(radii, lower), bisect_left(radii, upper) + 1


def _family(row):
    # Older databases only stored the display name assembled by the importer.
    label = row.get("config_name") or ""
    suffix = f"主臂{row['boom_len']:g}m"
    return "" if label == suffix else label.removesuffix("·" + suffix)


def select_chart(rows, model, config, boom, *, tag="", radius=None):
    """Never merge equal lengths from different counterweight / extension settings."""
    if boom is None:
        # A failed calculation can still show a uniquely identifiable family for review.
        candidates = [r for r in rows if not config or r.get("config_name") == config]
        if len({_family(r) for r in candidates}) != 1:
            return None
        selected = candidates[0]
    else:
        selected = next((r for r in rows if (r.get("config_name") or "") == (config or "")
                         and r["boom_len"] == boom), None)
        if not selected:
            return None
    family = _family(selected)
    series = [r for r in rows if _family(r) == family]
    return dict(
        tag=tag, brand=model["brand"], model=model["model"], tonnage=model.get("tonnage_class"),
        family=family, boom=boom, counterweight=selected.get("counterweight"),
        notes=list(dict.fromkeys(r["chart_note"] for r in series if r.get("chart_note"))),
        document=model.get("source_doc"),
        references=list(dict.fromkeys(r["source_ref"] for r in series if r.get("source_ref"))),
        points=[[r["radius"], r["boom_len"], r["rated_load"]] for r in series],
        used=[] if radius is None else [radius], controls=[] if radius is None else [radius],
    )


def trace_transfer(chart, segments, index):
    """Trace the same bins as check_chart, including ties and non-monotone charts."""
    ratings = {r: q for r, b, q in chart["points"] if b == chart["boom"]}
    radii = sorted(ratings)
    legs = {}
    for segment in segments:
        lower, upper = segment["radii"][index]
        if upper < radii[0] or lower > radii[-1]:
            continue
        start, stop = chart_interval(radii, lower, upper)
        for r in radii[start:stop]:
            if ratings[r] > 0:
                legs.setdefault(r, set()).add(segment["leg"])
    weakest = min((ratings[r] for r in legs), default=None)
    chart["used"] = sorted(legs)
    chart["controls"] = [r for r in chart["used"] if ratings[r] == weakest]
    chart["legs"] = sorted({leg for r in chart["controls"] for leg in legs[r]})
    chart["overloads"] = sorted({s["leg"] for s in segments
                                  if f"{chart['tag']} 机起重性能表负荷率超限" in s["unsafe"]})
    chart["pending"] = sorted({s["leg"] for s in segments if any(
        msg.startswith(chart["tag"] + " 机") and ("性能表" in msg or "负荷率" in msg or "额定起重量" in msg)
        for msg in s["unknown"])})
