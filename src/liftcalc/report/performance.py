"""Engineering report sections for the selected manufacturer's load charts."""
from collections import defaultdict
from itertools import groupby
from math import ceil

from liftcalc.crane.capability import DUAL_LIMIT, TOL

from .content import Section, Table, number, percent, performance_citation


def _name(chart):
    return f"{chart['brand']} {chart['model']}"


def _conditions(chart):
    conditions = [chart["family"]] if chart["family"] else []
    for note in chart["notes"]:
        # The pack also has transcription and validation comments. Only print operational clauses.
        for clause in note.split("；"):
            if any(k in clause for k in ("作业", "支腿", "吊钩吊具", "带活动配重", "推定")):
                conditions.append(clause)
    return "，".join(dict.fromkeys(conditions)) or "表中未详列作业条件，须核对实车及原厂资料"


def _sources(chart):
    refs = (performance_citation(ref, chart["document"]) for ref in chart["references"])
    return "、".join(dict.fromkeys(filter(None, refs))) or "资料出处待核"


def _values(chart):
    return {r: q for r, boom, q in chart["points"] if boom == chart["boom"]}


def _list(values):
    return "、".join(number(x) for x in values) + " m" if values else "—"


def _legs(legs):
    spans = []
    for _, group in groupby(enumerate(legs), lambda pair: pair[1] - pair[0]):
        block = [leg for _, leg in group]
        spans.append(f"P{block[0]-1} 至 P{block[-1]}")
    return "、".join(spans)


def single_section(chart, cap):
    if not chart["controls"]:
        return Section("起重机性能参数与查表依据", [
            f"{_name(chart)}，机型吨级 {number(chart['tonnage'], ' t 级')}，"
            f"计算总起重量 {number(cap['required'], ' t')}。本次未选出满足条件的表档，附表仅供复核。",
            f"性能表适用条件　{_conditions(chart)}。",
            f"查表依据　{_sources(chart)}。",
        ], role="lookup")
    values = _values(chart)
    radius = cap["max_radius"]
    radii = sorted(values)
    index = radii.index(radius)
    rows, marks = [], {}
    for i in range(max(0, index-1), min(len(radii), index+2)):
        rated = values[radii[i]]
        label = ("相邻内档", "本次采用", "相邻外档")[i-index+1]
        ratio = cap["required"] / rated if rated > 0 else None
        verdict = "待核" if ratio is None else (
            "满足" if cap["required"] <= rated * cap["limit"] + TOL else "超限")
        rows.append((label, number(radii[i]), number(rated), percent(ratio), verdict))
        if i == index:
            marks.update({f"{len(rows)}:{j}": "chosen" for j in range(5)})
        elif verdict == "超限":
            marks[f"{len(rows)}:4"] = "over"
    target = cap.get("target_radius")
    method = (f"指定工作幅度 {number(target, ' m')}，按表列幅度 {number(radius, ' m')} 取值。"
              if target is not None else "按本次计算条件反查最大工作幅度。")
    return Section("起重机性能参数与查表依据", [
        Table(("设备参数", "资料值", "本次采用参数", "计算取值"), [
            ("起重机型号", _name(chart), "主臂长度", number(chart["boom"], " m")),
            ("机型吨级", number(chart["tonnage"], " t 级"), "表列工作幅度", number(radius, " m")),
            ("工况配重", number(chart["counterweight"], " t"), "额定总起重量", number(values[radius], " t")),
            ("采用吊钩组质量", number(cap["hook_mass"], " t"), "计算总起重量", number(cap["required"], " t")),
        ], (.24, .28, .27, .21)),
        f"性能表适用条件　{_conditions(chart)}。",
        f"{method}下表仅比较起重性能表负荷率，上限为 {percent(cap['limit'])}。",
        Table(("取档说明", "幅度 (m)", "额定总起重量 (t)", "负荷率", "负荷率判定"),
              rows, (.2, .15, .26, .18, .21), kind="lookup", marks=marks),
        f"查表依据　{_sources(chart)}。",
    ], role="lookup")


def dual_section(charts, loads, limit=DUAL_LIMIT):
    rows, notes = [], []
    for chart in charts:
        tag = chart["tag"]
        gross = loads["AB".index(tag)]
        controls = chart["controls"]
        rated = _values(chart)[controls[0]] if controls else None
        rows.append((tag + " 机", _name(chart), number(chart["tonnage"]), number(chart["counterweight"]),
                     number(chart["boom"]), number(gross)))
        notes.append(f"{tag} 机适用条件　{_conditions(chart)}。")
        notes.append(f"{tag} 机涉及表列幅度 {_list(chart['used'])}。")
        if rated:
            leg = f"涉及区段 {_legs(chart['legs'])}。" if chart.get("legs") else ""
            notes.append(f"{tag} 机控制档为 {_list(controls)}，额定总起重量 {number(rated, ' t')}，"
                         f"最高负荷率 {number(gross)} ÷ {number(rated)} = {percent(gross/rated)}。{leg}")
        else:
            notes.append(f"{tag} 机无有效控制档，须复核表列范围。")
        if chart.get("overloads"):
            notes.append(f"{tag} 机已确认负荷率超限区段　{_legs(chart['overloads'])}。")
        if chart.get("pending"):
            notes.append(f"{tag} 机性能表待核区段　{_legs(chart['pending'])}。详见分段校核及证据。")
    return Section("起重机性能参数与查表依据", [
        Table(("机组", "起重机型号", "吨级 (t)", "配重 (t)", "主臂长 (m)", "计算总起重量 (t)"),
              rows, (.10, .24, .13, .13, .16, .24)),
        f"各机负荷率上限为 {percent(limit)}。控制档按所涉及有效表档中的最小额定总起重量确定。",
        *notes,
    ], role="lookup")


def _matrix(charts, lengths, values):
    radii = sorted({r for r, b in values if b in lengths})
    controls = defaultdict(list)
    used = set()
    for c in charts:
        for r in c["controls"]:
            controls[r, c["boom"]].append(c["tag"])
        used.update((r, c["boom"]) for r in c["used"])
    control_rows = {r for r, _ in controls}
    control_cols = {b for _, b in controls}
    marks = {}
    rows = []
    for j, b in enumerate(lengths, 1):
        if b in control_cols:
            marks[f"0:{j}"] = "axis"
    for i, r in enumerate(radii, 1):
        row = [number(r)]
        if r in control_rows:
            marks[f"{i}:0"] = "axis"
        for j, b in enumerate(lengths, 1):
            label = number(values.get((r, b)))
            key = f"{i}:{j}"
            if (r, b) in controls:
                marks[key] = "chosen"
                tag = "/".join(controls[r, b])
                if tag:
                    label += " " + tag
            elif (r, b) in used:
                marks[key] = "inrange"
            elif r in control_rows or b in control_cols:
                marks[key] = "axis"
            row.append(label)
        rows.append(tuple(row))
    return Table(("幅度 / m", *map(number, lengths)), rows, kind="matrix", marks=marks)


def appendices(charts):
    groups = defaultdict(list)
    for c in charts:
        groups[c["brand"], c["model"], c["family"]].append(c)
    output = []
    for group in groups.values():
        first = group[0]
        values = {(r, b): q for r, b, q in first["points"]}
        lengths = sorted({b for _, b in values})
        tags = "、".join(c["tag"] for c in group)
        label = f"{tags} 机　" if tags else ""
        legend = ("深色格标注各机控制档，蓝色格表示转运校核涉及的其他表档。" if "legs" in first else
                  "深色格为本次采用档。")
        if not any(c["controls"] for c in group):
            legend = "本次无可标示的有效表档。"
        caption = [f"性能表适用条件　{_conditions(first)}。",
                   "横列为主臂长度（m），纵列为工作幅度（m），表内为额定总起重量（t）。"
                   + legend + "“—”表示未列该组合。"]
        for c in group:
            if c["controls"]:
                who = c["tag"] + " 机" if c["tag"] else "本次"
                caption.append(f"{who}主臂 {number(c['boom'], ' m')}，表列幅度 {_list(c['controls'])}，"
                               f"额定总起重量 {number(_values(c)[c['controls'][0]], ' t')}。")
        parts = ceil(len(lengths)/11)
        width = ceil(len(lengths)/parts)
        for i in range(parts):
            subset = lengths[i*width:(i+1)*width]
            suffix = f"（{i+1}/{parts}）" if parts > 1 else ""
            output.append(Section(f"附表　{label}{_name(first)} 主臂起重性能表{suffix}", [
                *caption, _matrix(group, subset, values), f"资料出处　{_sources(first)}。",
            ], role="chart", landscape=len(lengths) > 7))
    return output
