"""Engineering content shared by the HTML and Word reports."""

import math
import re
from dataclasses import dataclass, field
from itertools import groupby
from math import ceil, floor

from liftcalc.core.result import ComputationResult, Verdict
from liftcalc.crane.capability import DUAL_LIMIT
from liftcalc.data.rear import rear_dimension
from liftcalc.drawing.primitives import Figure


@dataclass(frozen=True)
class Table:
    headers: tuple[str, ...]
    rows: list[tuple[str, ...]]
    widths: tuple[float, ...] = ()
    kind: str = ""
    marks: dict[str, str] = field(default_factory=dict)  # zero-based row:column, including header


@dataclass(frozen=True)
class Section:
    title: str
    blocks: list[str | Table | Figure]
    role: str = ""
    landscape: bool = False


@dataclass(frozen=True)
class Report:
    title: str
    status: str
    overview: str
    information: list[tuple[str, str]]
    sections: list[Section]


VERDICTS = {Verdict.PASS: "满足", Verdict.FAIL: "不满足", Verdict.NA: "待核或仅供记录"}


def number(value, unit="", *, precision=3):
    return "—" if value is None else f"{float(value):.{precision}f}".rstrip("0").rstrip(".") + unit


def percent(value):
    return "—" if value is None else f"{value:.2%}"


def bound(value, *, lower=False):
    rounded = floor(value * 1000) if lower else ceil(value * 1000)
    return number(rounded / 1000, " m")


def coordinates(values):
    return "（" + "，".join(number(value) for value in values) + "）"


def attribution(meta):
    return [(label, meta[key]) for label, key in (
        ("工程名称", "project"), ("设计人", "author"), ("日期", "date"),
    ) if meta.get(key)]


def performance_citation(reference, document=None):
    if not reference:
        return ""
    reference = reference.removesuffix("（回增系原表真实值，已核对）")
    source, _, page = reference.partition("#page=")
    imported = re.fullmatch(r".+\.csv(?: 第([^页]+)页)?", source, flags=re.IGNORECASE)
    if imported:
        source = document or ""
        page = imported[1] or ""
    if not source or source.lower().endswith(".csv"):
        return "原厂起重性能表" + (f"第 {page} 页" if page else "（资料名称待核）")
    if source.startswith(("https://", "http://")):
        return f"{source}#page={page}" if page else source
    source = re.sub(r"(?i)([.]pdf)（(?:docs/|lift/)[^）]+）", r"\1", source)
    name = source[:-4] if source.lower().endswith(".pdf") else source
    return f"《{name}》" + (f"第 {page} 页" if page else "")


def load_section(load):
    cg = load["cg"]
    beam = load.get("spreader")
    rows = [
        ("吊物尺寸（长 × 宽 × 高）", " × ".join(number(load[key]) for key in (
            "length_m", "width_m", "height_m")) + " m"),
        ("吊物质量", number(load["weight_t"], " t")),
        ("重心相对形心（x，y，z）", coordinates(cg[key] for key in "xyz") + " m"),
        (("顶面至吊梁吊点平面", number(beam["rise_m"], " m")) if beam
         else ("吊点内缩", number(load["lug_inset_m"], " m"))),
        ("吊物底面离地高度", number(load["clearance_m"], " m")),
        ("顶面至吊钩中心竖向距离", number(load["sling_height_m"], " m") +
         ("（按水平距离最远的上索与水平面成 60° 推算）" if load["sling_height_derived"] else "（输入）")),
    ]
    pose = load.get("pose")
    if pose:
        rows[-2:] = [
            ("最低角点离地高度", number(load["clearance_m"], " m")),
            ("等长吊索单肢长度", number(load["slings"][0]["length"], " m") +
             ("（按最大索间夹角 60° 估算）" if load["sling_height_derived"] else "")),
            ("钩心至吊点平面法向距离", number(load["sling_height_m"], " m")),
            ("自由悬吊倾角", f"{pose['tilt']:.3f}°"),
            ("长向 / 宽向高差（正端减负端）", f"{1000*pose['dx']:+.1f} / {1000*pose['dy']:+.1f} mm")]
    if beam and beam.get("layout"):
        spec=beam["layout"]
        rows.extend([("布置与连接",beam["label"]),("单根梁长 × 宽 × 上下挂点高差 / m",
            " × ".join(number(spec[k]) for k in ("length_m","width_m","height_m"))),
            ("单根梁质量",number(beam["mass_t"]/spec["count"]," t")),
            ("梁底至货物上表面净高（按下挂点平面）",number(beam["rise_m"]-spec["height_m"]," m")),
            ("上段高度（梁上吊点至钩心）",number(load["sling_height_m"]-beam["rise_m"]," m"))])
        if spec["kind"]!="frame":
            rows.append(("梁下连接点计算跨度（沿梁长，需核对实梁）",number(spec["lower_span_m"]," m")))
        if spec["count"]==2:
            rows.append((f"两梁上 / 下挂点间距（沿 {'Y' if spec['direction']=='x' else 'X'} 轴）",number(spec["upper_spacing_m"]," m")+" / "+number(spec["spacing_m"]," m")))
        for i,band in enumerate(beam.get("bands",[]),1):
            rows.append((f"B{i} 托底带几何展开长",number(band["length"]," m")))
    if beam and beam.get("upper_span_m"):
        rows.append(("上吊点间距（沿梁长）", number(beam["upper_span_m"], " m")))
    if beam and beam.get("min_side_offset_mm") is not None:
        offset, radius = beam["min_side_offset_mm"], beam["envelope_radius_mm"]
        rows.append(("下索中心线至侧面最小间距", number(offset, " mm")))
        rows.append(("侧面最小净距", f"{number(offset)} − {number(radius)} = {number(offset-radius)} mm（扣除包络半径）"
                     if radius else "下索及附件包络半径未提供，净距待核"))
    if pose:
        height = (f"{load['clearance_m']:.3f} + {pose['apex'][2]-pose['floor']:.3f} = "
                  f"{load['hook_height_m']:.3f} m（最低角点至钩心按倾斜后投影）")
    elif load.get("height_source") == "输入":
        height = number(load["hook_height_m"], " m") + "（指定值）"
    else:
        values = [load[key] for key in ("clearance_m", "height_m", "sling_height_m")]
        height = " + ".join(number(v) for v in values) + " = " + number(load["required_lift_height_m"], " m")
    rows.append(("所需吊钩中心离地高度", height))
    blocks = [
        "吊物按长方体处理。坐标原点为形心，x 沿长向且正向远离起重机，y 沿宽向，z 向上。单钩位于重心的铅垂线上。",
        Table(("项目", "取值"), rows, (.38, .62)),
    ]
    if beam:
        blocks += [
            " ".join(load["notes"]) if beam.get("layout") else "吊梁按刚性梁系处理，上下连接点在同一平面。梁吊点位于各吊耳销孔正上方，下索竖直。"
            "下索承担吊物自重，上索另计梁自重。梁与吊物重心水平投影重合。"
            "四点反力按竖向力和水平两轴力矩平衡求非负范围，名义值取区间中值。",
            Table(("下索", "托底带端点 (x, y, z) / m" if beam.get("bands") else "销孔中心 (x, y, z) / m", "索长 (m)", "名义拉力 (kN)", "静力范围 (kN)"), [
                (f"T{p['index']} / P{p['index']}", coordinates(p[k] for k in "xyz"), number(p["length"]),
                 number(p["force_kn"]) if p["force_kn"] is not None else "—", f"{p['min_kn']:.2f} 至 {p['max_kn']:.2f}" if p["min_kn"] is not None else "—")
                for p in beam["lower"]
            ], (.10, .32, .13, .20, .25)),
        ]
    if pose:
        blocks.append("四索等长，按刚体绕悬点自由转动至钩心与重心铅垂对齐。以该铅垂线与吊点平面的交点作双线性分配，"
                      "再按各索空间方向求名义拉力。四索体系静力不定，实际分配还取决于长度误差与刚度。")
    if load.get("slings"):
        blocks += [
            "各索仅受拉。名义拉力按竖向分担反力除以吊索与竖直方向夹角的余弦计算。"
            "表列静力上下限按各索分别求取，尚需结合额定承载和现场条件核对索具选型。",
            Table(("上索与位置" if beam else "索号与位置", "水平距离 (m)", "与竖直夹角 (°)", "竖向分担比例", "名义拉力 (kN)", "静力范围 (kN)"), [
                (f"{s['index']} {s['name']}", number(s["run"]), number(s["angle_deg"], precision=1),
                 percent(s["share"]) if s["share"] is not None else "—", number(s["force_t"] * 9.80665, precision=2) if s["force_t"] is not None else "—",
                 f"{s['equilibrium_min_kn']:.2f} 至 {s['equilibrium_max_kn']:.2f}"
                 if s.get("equilibrium_min_kn") is not None else "—")
                for s in load["slings"]
            ], (.15, .15, .19, .15, .16, .20)),
        ]
    if load.get("slings"):
        blocks.append(Table(("独立索号","几何长度 / m","索端连接"),[
            (("U" if beam else "S")+str(s["index"]),number(s["length"]),"吊钩至上吊耳" if beam else "吊钩至表面挂点")
            for s in load["slings"]],(.24,.32,.44)))
    if load.get("gear"):
        gear=load["gear"]
        blocks.extend([f"所选索具共 {len(gear['rows'])} 件，合计 {gear['mass_t']*1000:g} kg，已计入索具质量。"
                       "按各索静拉力上限与输入的单件 SWL 对照。未含索具自重对索力的影响，动载、角度折减和连接方式另核。",
            Table(("编号","名称及规格","长度 / m","自重 / kg","SWL / t","静力上限 / tf","结果"),
                  [(item["slot"],item["name"],number(item["length"]),number(item["mass_kg"]),
                    number(item["swl_t"]),number(item["demand_t"]) if item["demand_t"] is not None else "—",
                    item["status"]) for item in gear["rows"]],(.08,.26,.12,.12,.11,.15,.16))])
        if gear["pending"]:
            blocks.append(gear.get("pending_reason") or "部分索具待核。")
    return Section("吊物与重心", blocks)


def _single_checks(cap, case, load, checks):
    total, limit = cap["required"], cap["limit"]
    records = cap.get("records", [])
    rated = cap.get("rated_load")
    hook_rating = cap.get("hook_rated_t")
    rows = []
    if "included_angle_deg" in load:
        i, j = load["governing_pair"]
        rows.append(("钩心最大索间夹角", f"索 {i} 与 {j}，{load['included_angle_deg']:.3f}°",
                     "≤ 60°", "满足" if load["angle_ok"] else "不满足"))
    if "included_angle_deg" in load.get("spreader",{}):
        beam=load["spreader"]
        first,second=beam["governing_pair"]
        angle=beam["included_angle_deg"]
        rows.append(("下孔最大索间夹角", f"T{first} 与 T{second}，{angle:.3f}°","≤ 60°",
                     "满足" if angle<=60+1e-9 else "不满足"))
    if hook_rating is not None and all(key in case for key in ("payload", "rigging", "dynamic_factor")):
        demand = case["payload"] + (case["rigging"] + load.get("gear",{}).get("mass_t",0) + load.get("spreader", {}).get("mass_t", 0)) * case["dynamic_factor"]
        rows.append(("主吊钩组承载", number(demand, " t"), "≤ " + number(hook_rating, " t"),
                     "不满足" if demand > hook_rating + 1e-9 else "满足"))
    else:
        rows.append(("主吊钩组承载", number(cap.get("hook_mass"), " t") + "（吊钩组质量）", "额定起重量", "待核"))
    if rated:
        rows.append(("起重性能表负荷率", f"{number(total)} ÷ {number(rated)} = {percent(cap['utilization'])}",
                     "≤ " + percent(limit), "满足"))
    elif cap.get("closest_utilization") is not None:
        rows.append(("最有利表档负荷率", percent(cap["closest_utilization"]), "≤ " + percent(limit), "不满足"))
    else:
        reasons = {record["reason"] for record in records}
        rows.append(("起重性能表负荷率", "已核对表列候选", "≤ " + percent(limit),
                     "不满足" if reasons == {"负荷率超限"} else "见候选表"))
    height = next((check for check in checks if check.id == "capability.lift_height"), None)
    if height is not None:
        demand, available = height.inputs["required"], height.inputs["available"]
        rows.append(("起升高度", number(available, " m"), "≥ " + number(demand, " m"), VERDICTS[height.verdict]))
    elif load:
        target = load.get("hook_height_m", load.get("required_lift_height_m"))
        height_failures = [row["lift_height"] for row in records if row["reason"] == "起升高度不足"]
        if height_failures and {row["reason"] for row in records} == {"起升高度不足"}:
            rows.append(("起升高度", number(max(height_failures), " m") + "（候选最大值）",
                         "≥ " + number(target, " m"), "不满足"))
        else:
            rows.append(("起升高度", "缺少已采用工况的校核结果", "≥ " + number(target, " m"), "待核"))
    blocks = []
    if rated:
        adopted = next((row for row in records
                        if (row["config"], row["boom_len"], row["radius"])
                        == (cap.get("config"), cap["boom_len"], cap["max_radius"])), {})
        blocks.append(
            f"采用{cap.get('config') or '所选机型工况'}，起重臂长度 {number(cap['boom_len'], ' m')}，"
            f"表列工作幅度 {number(cap['max_radius'], ' m')}，额定总起重量 {number(rated, ' t')}。"
        )
        if adopted.get("source_ref"):
            blocks.append(f"采用表档出处为 {performance_citation(adopted['source_ref'], cap.get('source_doc'))}。")
        rear = rear_dimension((case.get("crane") or {}).get("brand", cap.get("brand", "")),
                              cap.get("model", ""), cap.get("config"),
                              offset_m=cap.get("rear_offset_m", "auto"))
        if rear.label:
            blocks.append(f"立面图{rear.label}。" + (rear.basis + "。" if rear.basis else ""))
    elif cap.get("shortfall_t") is not None:
        blocks.append(f"最有利表档工作幅度 {number(cap['closest_radius'], ' m')}。计算总起重量超过该档允许值 "
                      f"{number(cap['shortfall_t'], ' t')}。")
    if cap.get("hook_source_ref"):
        blocks.append(f"主吊钩组资料出处为 {performance_citation(cap['hook_source_ref'])}。")
    blocks.append(Table(("校核项目", "计算或表列值", "判据", "判定"), rows, (.24, .37, .22, .17)))
    return Section("采用工况与逐项校核", blocks)


def _candidate_section(cap):
    groups = {}
    for row in cap.get("records", []):
        groups.setdefault((row["config"], row["boom_len"]), []).append(row)
    rows = []
    for (config, boom), group in groups.items():
        selected = next((row for row in reversed(group) if row["reason"] == "满足"), None)
        if selected:
            other = next((row for row in group if row["radius"] > selected["radius"]), None)
        else:
            other = max(group, key=lambda row: row["rated_load"])
        reason = f"{number(other['radius'], ' m')} {other['reason']}" if other else "—"
        rows.append((config or "默认", number(boom), number(selected["radius"]) if selected else "—", reason))
    if not rows:
        return None
    return Section("候选性能表工况", [
        "指定工作幅度时，每组工况与臂长向外取可覆盖的表档。反查时记录通过的最大表列幅度"
        "及其后的首个表档。没有通过表档的组记录额定起重量最大的候选及其判定。",
        Table(("性能表工况", "臂长 (m)", "通过幅度 (m)", "其余代表表档及判定"), rows, (.36, .14, .18, .32)),
    ])


def design_report(result: ComputationResult, *, title=None, case_payload=None, figure=None, figures=None):
    case = result.aux.get("case") or case_payload or {}
    meta = (case_payload or case).get("meta") or {}
    cap, load = result.aux.get("capability") or {}, result.aux.get("load") or {}
    information = attribution(meta)
    if result.data_version:
        information.append(("性能资料版本" if cap else "资料版本", result.data_version))
    if result.input_digest:
        information.append(("计算编号", result.input_digest[:8].upper()))
    if not cap:
        if title is None:
            title = "工程校核计算书"
        checks = [
            Section(check.title, [*[text for text in (check.substituted, check.source) if text],
                                  Table(("计算值", "限值", "利用率", "判定"), [(
                                      number(check.value, f" {check.unit}".rstrip()),
                                      number(check.limit, f" {check.unit}".rstrip()),
                                      percent(check.ratio), VERDICTS[check.verdict])]), *check.notes])
            for check in result.checks
        ]
        if result.warnings:
            checks.append(Section("待复核事项", result.warnings))
        return Report(title, VERDICTS[result.verdict], "校核对象与计算判据见各分项记录。", information, checks)

    dual = cap.get("mode") == "dual"
    title = title or ("双机静态抬吊校核计算书" if dual else "单机吊装设计计算书")
    crane = case.get("crane") or {}
    target = cap.get("target_radius")
    information += [
        ("起重机", " ".join(filter(None, (crane.get("brand"), crane.get("model", cap.get("model")))))),
        ("工作目的", f"校核指定工作幅度 {number(target, ' m')}" if target is not None else "反查最大工作幅度"),
    ]
    status = cap.get("status") or ("满足" if cap["ok"] else "不满足")
    spreader = load.get("spreader") or {}
    if not dual and status == "满足" and (
        (spreader.get("min_side_offset_mm") is not None and not spreader.get("envelope_radius_mm"))
        or cap.get("hook_rated_t") is None or (load and not any(
            check.id == "capability.lift_height" for check in result.checks
        ))
    ):
        status = "表列承载满足，另有待核"
    overview = (cap.get("explanation") or "双机静态分载条件及分别采用的性能表工况见正文。")
    overview = overview.replace("并绘制立面", "").replace("；", "。")
    payload = case.get("payload", load.get("weight_t"))
    hook = cap.get("hook_mass", case.get("hook_mass"))
    rigging, factor = case.get("rigging"), case.get("dynamic_factor")
    if load.get("gear"):
        rigging = (rigging or 0) + load["gear"]["mass_t"]
    beam = load.get("spreader")
    composition = [
        ("吊物质量", number(payload, " t")), ("吊钩组质量", number(hook, " t")),
        *([("吊梁质量", number(beam["mass_t"], " t"))] if beam else []),
        ("其他吊具及索具质量" if beam else "吊具及索具质量", number(rigging, " t")), ("索具动载系数", number(factor)),
        ("计算总起重量", number(cap["required"], " t")),
    ]
    if all(value is not None for value in (payload, hook, rigging, factor)):
        suspended = f"({number(rigging)} + {number(beam['mass_t'])})" if beam else number(rigging)
        composition.append(("代入式", f"{number(payload)} + {number(hook)} + {suspended} × "
                            f"{number(factor)} = {number(cap['required'], ' t')}"))
    sections = [Section("校核依据与计算条件", [
        "起重能力取自所选机型的原厂起重性能表。吊物、吊钩组及索具参数取自本次工况输入和已采用的机型资料。",
        f"计算总起重量为吊物质量、吊钩组质量及计入动载系数的吊具和索具质量之和。"
        f"本次采用的负荷率上限为 {percent(cap['limit'])}。",
        Table(("项目", "计算取值"), composition, (.43, .57)),
    ])]
    if load:
        sections.append(load_section(load))
    from .performance import appendices, dual_section, single_section

    charts = result.aux.get("performance_charts", [])
    if dual:
        if charts:
            sections.append(dual_section(charts, [cap[k]["required"] for k in ("left", "right")], cap["limit"]))
        split = cap["split"]
        basis = ("按重心位置分配。两吊点长向坐标为 "
                 f"{number(split['left_x'])} m 和 {number(split['right_x'])} m。"
                 if split["basis"] == "cg" else "按输入条件采用默认分载比例。")
        sections.append(Section("双机抬吊的负荷分配", [
            basis + f"放大前的计算总起重量乘不同步系数 {number(cap['asynchronism'])} 后，按比例分配至两机。",
            Table(("机组", "分担比例", "计算总起重量 (t)", "最大工作幅度 (m)", "负荷率", "判定"), [
                (f"{label} {side['model']}", percent(split[key+"_share"]), number(side["required"]),
                 number(side["max_radius"]), percent(side["utilization"]), "满足" if side["ok"] else "不满足")
                for key, label in (("left", "主吊"), ("right", "辅吊")) for side in (cap[key],)
            ]),
        ]))
    else:
        if charts:
            sections.append(single_section(charts[0], cap))
        sections.append(_single_checks(cap, case, load, result.checks))
        candidates = _candidate_section(cap)
        if candidates:
            sections.append(candidates)
    for record in result.aux.get("review",[]):
        if record["code"] != 4:
            continue
        sections.append(Section(record["title"],[
            Table(tuple(record["headers"]),[tuple(row) for row in record["rows"]]),
            *record["issues"], *record["notes"]]))
    sections.append(Section("审查结论与待核事项", [
        f"本次校核判定为{status}。{overview.rstrip('。')}。",
        *dict.fromkeys([*result.warnings, *load.get("notes", [])]),
        "实车配重、支腿状态、作业方位、吊点与索具承载及场地条件由工程审查确认。",
    ]))
    sections.extend(appendices(charts))
    if figures:
        for f in figures:
            sections.append(Section(f"附图 {f.meta.get('code','')} {f.title}", [f]))
    elif figure is not None:
        sections.append(Section("附图", [figure]))
    return Report(title, status, overview.rstrip("。") + "。", information, sections)


def transfer_report(case, result, drawings, meta, charts=()):
    information = attribution(meta)
    beam = case.beam
    scope = ("按共用平衡梁与吊物同步水平运动、上索与下索均竖直计算。按梁上吊点确定工作幅度，"
             "梁的平面矩形包络与吊物分别校核障碍物和两机占地净距。" if beam else
             "按水平刚体、两个固定吊点及两根竖向吊索进行静力分载。")
    if case.independent:
        scope = "两台起重机各竖直悬吊一根独立吊梁，每梁两根竖直下索。两梁及吊物同步水平运动，分别检查三者的平面包络。"
    geometry = Table(("项目", "取值"), [
        ("吊物尺寸（长 × 宽 × 高）", " × ".join(number(v) for v in (case.length, case.width, case.height)) + " m"),
        ("吊物质量", number(case.mass, " t")),
        ("重心 G", coordinates(case.cg) + " m"),
        ("吊钩投影 UA 和 UB" if case.independent else "梁上吊点 UA 和 UB" if beam else "吊点 A 和 B", " / ".join(coordinates(lug) for lug in case.hooks) + " m"),
        ("起吊与落位姿态（X，Y，纵轴方向角）",
         " / ".join(f"（{number(x, ' m')}，{number(y, ' m')}，{number(yaw, '°')}）"
                    for x, y, yaw in (case.start, case.end))),
        ("载荷放大系数", number(case.factor)),
        ("每台起重机负荷率上限", percent(DUAL_LIMIT)),
        ("要求的水平净距", number(case.plan_clearance, " m")),
        *((f"{tag} 机占地与起重臂包络",
           f"{number(c.footprint_length)} × {number(c.footprint_width)} m，"
           f"起重臂水平包络半宽 {number(c.boom_buffer, ' m')}")
          for tag, c in zip("AB", case.cranes)),
        *((f"障碍物 {i}", f"场地中心 {coordinates((x, y))} m，禁入半径 {number(radius, ' m')}")
          for i, (x, y, radius) in enumerate(case.obstacles, 1)),
    ], (.48, .52))
    sections = [Section("校核范围与输入条件", [
        scope + "转运校核覆盖工作幅度、负荷率和水平净距。"
        "起升高度、起升与下放过程以及支腿地基承载需另行核对。",
        "吊点与重心采用以吊物形心为原点的局部坐标。起吊、落位和障碍物采用场地坐标，纵轴方向角从场地 X 轴逆时针量取。",
        geometry,
    ])]
    if gear := result.get("gear"):
        sections.append(Section("单件索具与安全工作载荷对照", [
            f"已选索具合计 {gear['mass_kg']:g} kg。各件自重已计入对应吊机或下吊点，未选件及附件另计。",
            ("下索 T1～T4 对应 P1～P4，取梁端拉力，共用梁按各索静力上限分别核对。"
             "上索按单肢静拉力取值，未计上索自重对索力的影响。" if beam else
             "直吊索 SA、SB 取本侧吊物分担静载，未计索具自重对索力的影响。")
            + "动载、挂法折减及连接件另核。",
            Table(("编号","名称及规格","单件自重 (kg)","SWL (t)","静拉力 (tf)","对照结果"), [
                (row["slot"],row["name"],number(row["mass_kg"]),number(row["swl_t"]),
                 number(row["demand_t"]),row["status"]) for row in gear["rows"]
            ], (.09,.30,.15,.12,.15,.19)),
        ]))
    if case.independent:
        state = case.beam_statics()
        g = state["resultant"]
        ua,ub = case.hooks
        span = math.dist(ua,ub)
        sections.append(Section("独立吊梁与四根垂直下索", [
            "每根梁的几何中心在两下吊点中点，沿表中第一点指向第二点为正向。上吊点及梁重心偏距从梁中心量起。",
            Table(("吊梁与配对","长 × 宽 (m)","梁重 (t)","孔距 (m)","上吊点偏距 (m)","重心偏距 (m)"),[
                (f"{tag}  P{bar.pins[0]}、P{bar.pins[1]}",f"{bar.length:g} × {bar.width:g}",number(bar.mass),
                 number(check["span"]),number(bar.upper_offset),number(bar.cg_offset))
                for tag,bar,check in zip("AB",beam.bars,state["bars"])
            ],(.18,.17,.12,.13,.21,.19)),
            f"按吊物、两根梁及下索具自重取矩，合成重心投影为 {coordinates(g)} m，位于 UA、UB 之间。"
            f"A 机静载 = {state['total']:.3f} × {math.dist(g,ub):.4f} ÷ {span:.4f} ≈ {state['bars'][0]['support']:.3f} t。"
            f"B 机静载为 {state['bars'][1]['support']:.3f} t。",
            "双肢上索按等长对称布置，上吊点偏距取双耳中点偏距。每肢静拉力按梁上竖向反力除以两倍夹角半角余弦计算。"
            "此处忽略上索自重，上索具质量另计入起重机总起重量。梁体受压及吊耳受力另核。",
            Table(("吊梁","上部悬挂","上耳间距 (m)","两肢夹角","单肢静拉力 (kN)"),[
                (p["name"],"对称双肢" if p["angle"] else "单吊耳",number(p["upper_span"]) if p["angle"] else "—",
                 number(p["angle"],"°") if p["angle"] else "—",number(p["upper_kn"])) for p in state["bars"]
            ],(.14,.21,.20,.18,.27)),
            "各梁以第一下吊点取矩。第二下索梁端反力等于上吊点反力矩减梁自重力矩，再除以下吊点间距。"
            "其余竖向力由第一下索承担。梁端索力扣除对应下索具自重得到吊物端索力。索长仅为图示。",
            Table(("梁 / 下索","销孔中心 XYZ (m)","图示长度 (m)","索具 (t)","吊物端 (kN)","梁端 (kN)"),[
                (f"{p['tag']} / P{i}",coordinates(p["point"]),number(p["length"]),number(p["rigging"]),
                 number(p["force_kn"]),number(p["top_kn"])) for i,p in enumerate(state["lower"],1)
            ],(.12,.29,.16,.11,.17,.15)),
            "梁下计算载荷由各上吊点分担静载扣除本梁质量，再乘载荷放大系数。额定值须与实际孔位及工况一致。",
            Table(("吊梁","梁下静载 (t)","计算载荷 (t)","额定载荷 (t)","结论"),[
                (p["name"], number(p["load"]),number(p["demand"]),number(p["rating"]) if p["rating"] else "未提供",p["status"])
                for p in state["bars"]
            ],(.16,.22,.22,.22,.18)),
            (f"下索及附件包络半径 {beam.envelope_radius_mm:g} mm。" if beam.envelope_radius_mm else
             "侧吊下索仅检查中心线，附件净距待核。" if state["side_pending"] else "下索连接吊物顶面。"),
            "应另核实车辆指定吊点、实际梁孔位、梁体及吊耳强度、索具承载、稳定性和不同步导致的载荷转移。",
        ]))
    elif beam:
        state = case.beam_statics()
        g = state["resultant"]
        ua,ub = case.hooks
        span = math.dist(ua,ub)
        sections.append(Section("共用平衡梁与两级静力分载", [
            "平衡梁上设 UA、UB 两个吊点，各接一台起重机。梁下四个连接点与吊物 P1 至 P4 的水平坐标相同，"
            "下索保持竖直。梁框与吊物长宽方向平行，坐标原点为吊物形心。",
            Table(("平衡梁参数", "取值"), [
                ("梁框长 × 宽", f"{number(beam.length)} × {number(beam.width)} m"),
                ("梁中心水平坐标", coordinates(beam.center)+" m"),
                ("梁质量及梁重心水平坐标", f"{number(beam.mass,' t')}，{coordinates(beam.cg)} m"),
                ("合成重心的水平坐标", coordinates(g)+" m"),
                ("下索及附件包络半径",number(beam.envelope_radius_mm," mm") if beam.envelope_radius_mm else "未填写"),
            ], (.48,.52)),
            "四根下索按竖向合力、两个方向的力矩平衡和索力非负求静力可行范围。"
            "各索极值不一定同时出现，单根实际索力需结合刚度、索长误差及调平另核。长度仅用于图示。",
            Table(("下索","销孔中心 XYZ (m)","图示长度 (m)","下索具 (t)","吊物端索力范围 (kN)"),[
                (f"P{i}",coordinates(p["point"]),number(p["length"]),number(p["rigging"]),
                 f"{p['min_kn']:.2f} ～ {p['max_kn']:.2f}") for i,p in enumerate(state["lower"],1)
            ],(.10,.30,.16,.15,.29)),
            "吊物、梁及四组下索具分别按其水平坐标取矩，求合成重心。两机上吊点静载按合成重心分配，"
            "与单根下索在可行范围内的具体取值无关。",
            f"合成重心至 UB 的距离为 {math.dist(g,ub):.4f} m，至 UA 的距离为 {math.dist(g,ua):.4f} m。"
            f"上吊点间距为 {span:.4f} m。A 机分担静载 = {state['total']:.3f} × {math.dist(g,ub):.4f} ÷ "
            f"{span:.4f} ≈ {state['total']*state['shares'][0]:.3f} t。B 机分担静载为 {state['total']*state['shares'][1]:.3f} t。",
            f"梁下计算载荷 = ({case.mass:g} + {sum(case.lower_masses):g}) × {case.factor:g} = "
            f"{state['demand']:.3f} t。本吊点布置额定载荷" +
            (f" {beam.rating:g} t，{state['status']}。" if beam.rating else "未提供，待核。"),
            *(["侧吊下索仅检查中心线，附件与货物实际净距待核。"] if state["side_pending"] else []),
            "本项仅比较梁下计算载荷和所填额定载荷。须另核实吊点布置是否获准、梁体与吊耳强度、索具承载、"
            "整体稳定性以及两机不同步引起的载荷转移。",
        ]))
    if not drawings:
        sections[0].blocks.append(Table(("机组", "指定机型", "性能表工况"), [
            (tag, f"{c.brand} {c.model}", c.config or "自动选择")
            for tag, c in zip("AB", case.cranes)
        ], (.20, .35, .45)))
        sections.append(Section("未生成可用轨迹的原因", [result["summary"], *result["reasons"]]))
        return Report("双机抬吊上轨设计计算书", "未生成可用轨迹", result["summary"], information, sections)

    segments = result["segments"]
    status = ("不通过" if any(s["unsafe"] for s in segments) else
              "待核" if any(s["unknown"] for s in segments) else "所列校核满足")
    clearance = result["clearance"]
    overview = (f"水平净距下界 {bound(clearance['lower_m'], lower=True)}，控制位置为 P{clearance['leg']-1} 至 "
                f"P{clearance['leg']}，涉及{clearance['pair']}。")
    from .performance import appendices, dual_section

    sections.append(Section("静力分载与起重机工况", [
        ("各机分担静载含吊物、下索具及梁自重。各机计算总起重量为分担静载与本机梁上索具质量之和"
         "乘载荷放大系数，再加本机主吊钩组质量。" if beam else
         "在两吊点连线上，以重心投影至对侧吊点的距离除以两吊点间距，得到本侧分担比例。"
         "各机计算总起重量为分担吊物质量与本侧吊索具质量之和乘载荷放大系数，再加本机主吊钩组质量。"),
        Table(("机组与机型", "分载与计算总起重量", "采用工况与臂长", "回转中心与轴向"), [
            (f"{tag} {c.brand} {c.model}",
             f"{percent(share)} · {number(share*case.suspended_mass, ' t')} / {number(gross, ' t')}",
             f"{c.config} · {number(c.boom, ' m')}",
             coordinates(c.center) + f" m · {number(c.heading)}°")
            for tag, c, share, gross in zip("AB", case.cranes, result["shares"], result["loads"])
        ], (.22, .25, .30, .23)),
        *(f"{tag} 机端视图{rear.label}。{rear.basis}。"
          for tag, c in zip("AB", case.cranes)
          if (rear := rear_dimension(c.brand, c.model, c.config)).basis),
        Table(("机组", "分担静载 (t)" if beam else "吊物分担质量 (t)", "梁上索具 (t)" if beam else "吊索具质量 (t)", "主吊钩组质量 (t)", "主吊钩组额定起重量 (t)"), [
            (tag, number(share*case.suspended_mass), number(rigging), number(c.hook), number(c.hook_rating))
            for tag, c, share, rigging in zip("AB", case.cranes, result["shares"], case.upper_masses)
        ], (.12, .22, .2, .21, .25)),
    ]))
    if charts:
        sections.append(dual_section(charts, result["loads"]))
    sections.append(Section("转运路径与分段校核", [
        overview,
        "各段按工作幅度包络查同一组工况和臂长。区间内存在较大表列幅度时向外取档。",
        Table(("区段", "A 机幅度上界 / 负荷率", "B 机幅度上界 / 负荷率", "判定"), [
            (f"P{leg-1} 至 P{leg}", *(
                bound(max(s["radii"][i][1] for s in group)) + " / " +
                percent(max((s["ratios"][i] for s in group if s["ratios"][i] is not None), default=None))
                for i in (0, 1)),
             "不通过" if any(s["unsafe"] for s in group) else
             "待核" if any(s["unknown"] for s in group) else "满足")
            for leg, grouped in groupby(segments, key=lambda s: s["leg"]) for group in (list(grouped),)
        ], (.17, .32, .32, .19)),
    ]))
    issues = {}
    for segment in segments:
        for key, label in (("unsafe", "不通过"), ("unknown", "待核")):
            for reason in segment[key]:
                issue = (segment["leg"], label, reason)
                evidence = (segment.get("evidence") or {}).get(reason, {})
                ranges = issues.setdefault(issue, [])
                if ranges and ranges[-1][1] == segment["start"]:
                    start, _, previous = ranges[-1]
                    ranges[-1] = (start, segment["end"], previous or evidence)
                else:
                    ranges.append((segment["start"], segment["end"], evidence))
    if issues:
        sections.append(Section("不通过与待核证据", [Table(("区段与进度", "校核问题", "记录与数值"), [
            (f"P{leg-1} 至 P{leg} · {percent(start)} 至 {percent(end)}",
             f"{label} · {reason}",
             (f"{percent(evidence['progress'])}　" if evidence.get("progress") is not None else "")
             + (evidence.get("text") or "详见对应区段的校核条件。"))
            for (leg, label, reason), ranges in issues.items() for start, end, evidence in ranges
        ], (.23, .31, .46))]))
    sections.append(Section("审查结论与待核事项", [
        f"本次转运方案判定为{status}。{overview}",
        "复核时应核对两机实际配重、支腿状态及允许作业方位，确认现场边界与障碍物位置，并校核两机起重臂和吊具的三维净距。",
    ]))
    sections.extend(appendices(charts))
    sections.append(Section("起吊与转运图纸", list(drawings)))
    return Report("双机抬吊上轨设计计算书", status, overview, information, sections)
