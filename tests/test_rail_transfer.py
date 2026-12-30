import json
import math
import random
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree

import ezdxf
import pytest

from liftcalc.crane.transfer import (Box, Transfer, analyze, candidate_rank, candidate_routes, clearance,
                                     dominated_overload, interpolate_hook, plan_transfer, segment_gap, station_shift,
                                     world)
from liftcalc.data.repo import Repo
from liftcalc.dusk import DesktopApi
from liftcalc.drawing.annotation import _edges, stroke_text_interval
from liftcalc.drawing.body import MAIN_WINCH, MAIN_WINCH_RADIUS, WHEEL_R
from liftcalc.drawing.figures import HINGE_H, LIFT_SHEAVE_RADIUS
from liftcalc.drawing.primitives import Circle, Line, Polyline, Text, item_bbox
from liftcalc.drawing.style import LAYER_OUTLINE, LAYER_RIGGING, LAYER_TRACE_A, LAYER_TRACE_B
from liftcalc.drawing.sheet import overlaps
from liftcalc.drawing.transfer import crane_elevation, first_gate_crossing, sheets, statics

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("automatic_charts", [False, True])
def test_automatic_stagger_around_opposing_obstacles(automatic_charts):
    data = json.loads((ROOT/"cases/rail-transfer-auto-stagger.json").read_text("utf8"))
    left, right = data["transfer"]["cranes"]
    assert all("center" not in c for c in (left, right))
    if automatic_charts:
        del left["config"], left["boom"], right["boom"]
    result = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert all(c["boom"] > 0 for c in result["configurations"])
    assert result["configurations"][1]["config"] == right["config"]
    a,b = (c["center"] for c in result["stations"])
    assert a[0] > b[0] and math.dist(a,b) < data["transfer"]["length"]
    assert result["clearance"]["lower_m"] >= data["transfer"]["plan_clearance"]
    for segment in result["segments"]:
        assert not segment["unsafe"] and not segment["unknown"]
        assert all(upper < 12 for _,upper in segment["radii"])
        assert max(segment["ratios"]) < .4


def test_obstacle_shift_merges_overlaps_and_respects_corridor(data):
    crane = Transfer.model_validate(data["transfer"]).cranes[0].model_copy(
        update={"center":(0,0),"footprint_length":10,"footprint_width":5})
    # Rotated longitudinal axis: the two disks exclude overlapping stations.
    obstacles = [(0,0,1),(0,6,1)]
    assert station_shift(crane,obstacles,math.pi/2,.5,-13,13) == pytest.approx(-6.5)
    assert station_shift(crane,obstacles,math.pi/2,.5,-6,13) == pytest.approx(12.5)
    assert station_shift(crane,obstacles,math.pi/2,.5,-6,12) is None
    assert station_shift(crane,[(0,3.4,1)],0,.5,-10,10) == pytest.approx(-6.2)


def test_segment_to_footprint_matches_distances_to_its_edges():
    rng = random.Random(123)
    for heading in (0, 25, 90):
        box = Box((1, -2), 10, 4, heading)
        assert box.segment_distance((1, -2), (1, -2)) == 0
        for _ in range(80):
            a, b = ((rng.uniform(-12, 12), rng.uniform(-12, 12)) for _ in range(2))
            expected = min(segment_gap(a, b, box.corners[i-1], p) for i, p in enumerate(box.corners))
            if box.separation((*a, 1, 0), 0, 0) <= 0 or box.separation((*b, 1, 0), 0, 0) <= 0:
                expected = 0
            assert box.segment_distance(a, b) == pytest.approx(expected, abs=1e-12)


def test_staggered_cranes_allow_oblique_passage():
    data = json.loads((ROOT/"cases/rail-transfer-oblique.json").read_text("utf8"))
    result = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert result["clearance"]["lower_m"] >= .5
    assert all(not s["unsafe"] and not s["unknown"] for s in result["segments"])
    path = Transfer.model_validate(data["transfer"]).model_copy(update={"waypoints":result["poses"][1:-1]})
    pose, yaw, travel = first_gate_crossing(path)
    assert 11*pose[0]-3*pose[1] == pytest.approx(0, abs=1e-8)
    assert 5 < yaw < travel < 45
    svg = result["drawings"][1]["svg"]
    assert f"吊物纵轴 {yaw:.1f}°" in svg and f"形心移动方向 {travel:.1f}°" in svg


def test_gate_touch_and_crossing_beyond_centres_are_not_transits(data):
    case = Transfer.model_validate(data["transfer"])
    case.start = (-2,0,30)
    case.waypoints = [(0,0,30)]
    case.end = (-1,0,30)
    assert first_gate_crossing(case) is None
    case.end = (1,0,30)
    _, yaw, travel = first_gate_crossing(case)
    assert (yaw,travel) == pytest.approx((30,0))
    case.start,case.end,case.waypoints = (-2,20,0),(1,20,0),[]
    assert first_gate_crossing(case) is None


def test_skew_candidates_preserve_projected_body_clearance():
    data = json.loads((ROOT/"cases/rail-transfer-1m-clearance.json").read_text("utf8"))
    case = Transfer.model_validate(data["transfer"])
    signs = set()
    for route in candidate_routes(case):
        if len(route) != 2:
            continue
        entry, departure = route
        angle = math.radians(entry[2])
        width = case.length*abs(math.sin(angle)) + case.width*abs(math.cos(angle))
        # The inner faces are at y = +/-3 m. Centre drift uses the residual width.
        assert max(abs(entry[1]),abs(departure[1])) + width/2 + case.plan_clearance <= 3+1e-9
        signs.add((math.copysign(1,math.tan(angle)),math.copysign(1,departure[1]-entry[1])))
    assert len(signs) == 4


@pytest.fixture
def data():
    data = json.loads((ROOT/"cases/rail-transfer-demo.json").read_text(encoding="utf-8"))
    case = data["transfer"]
    case.update(auto_route=False, auto_stations=False, waypoints=[[-10,-.3,6],[0,0,3],[10,0,0]])
    for crane,y in zip(case["cranes"],(-5.5,5.5)):
        crane.update(center=[0,y],footprint_length=6,footprint_width=6)
    return data


def independent_input():
    return json.loads((ROOT/"cases/rail-transfer-independent.json").read_text("utf8"))["transfer"]


def test_independent_beams_have_two_separate_moment_balances():
    data = independent_input()
    rig = data["beam"]
    rig["points"][0][2] = .5
    rig["bars"][0].update(upper_span=0, upper_offset=.12, cg_offset=-.2)
    rig["bars"][1].update(upper_offset=.12)
    data["cg"][1] = (.12*16.95+.2*.35)/16
    case = Transfer.model_validate(data)
    state = case.beam_statics()
    assert case.hooks == ((-4.2,.12),(4.2,.12))
    assert len(case.upper_eyes(0)) == 1 and len(case.upper_eyes(1)) == 2
    assert state["lower"][0]["length"] == pytest.approx(2.35)
    assert state["bars"][1]["upper_kn"] == pytest.approx(
        9.80665*state["bars"][1]["support"]/(2*math.cos(math.radians(27.5))))
    assert sum(p["force_kn"] for p in state["lower"]) == pytest.approx(case.mass*9.80665)
    for axis in (0,1):
        assert sum(p["force_kn"]*p["point"][axis] for p in state["lower"]) == pytest.approx(
            9.80665*case.mass*case.cg[axis])
    for bar,check in zip(case.beam.bars,state["bars"]):
        left,right = (state["lower"][n-1]["top_kn"] for n in bar.pins)
        assert left + right == pytest.approx(check["load"]*9.80665)
        assert (right-left)*check["span"]/2 == pytest.approx(
            9.80665*(check["support"]*bar.upper_offset-bar.mass*bar.cg_offset))


@pytest.mark.parametrize("bad", [dict(included_deg=61), dict(upper_span=4), dict(length=3)])
def test_independent_upper_attachment_limits(bad):
    data = independent_input()
    data["beam"]["bars"][0].update(bad)
    with pytest.raises(ValueError):
        Transfer.model_validate(data)


def test_independent_beams_reject_unworkable_layouts():
    data = independent_input()
    data["beam"]["bars"][1]["pins"] = [1,4]
    with pytest.raises(ValueError,match="各使用一次"):
        Transfer.model_validate(data)
    data = independent_input()
    for bar,pins in zip(data["beam"]["bars"],([1,4],[2,3])):
        bar.update(length=10,pins=pins)
    with pytest.raises(ValueError,match="相交"):
        Transfer.model_validate(data)
    data = independent_input()
    data["beam"]["bars"][0]["upper_offset"] = .1
    with pytest.raises(ValueError,match="合成重心偏离"):
        Transfer.model_validate(data).shares()
    data = independent_input()
    for bar in data["beam"]["bars"]:
        bar.update(upper_span=0,upper_offset=1.65)
    data["cg"][1] = 0
    data["beam"]["bars"][1]["upper_offset"] = -1.65
    data["cg"][0] = -.05*4.2/16
    with pytest.raises(ValueError,match="无法保持受拉"):
        Transfer.model_validate(data).shares()


def test_independent_beam_ratings_and_tip_clearance(tmp_path):
    from liftcalc.data.importer import build_db
    db = tmp_path/"rig.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack",db,"test")
    data = independent_input()
    data.update(auto_stations=False,auto_route=False,start=[0,0,0],end=[0,0,0])
    for c,y in zip(data["cranes"],(-10,10)):
        c.update(center=[0,y],footprint_width=4)
    a,b = data["beam"]["bars"]
    a.update(rating=None)
    b.update(rating=10)
    case = Transfer.model_validate(data)
    result = analyze(case, Repo(db), diagnostics=True)
    assert all("A 吊梁额定载荷待核" in s["unknown"] and "B 吊梁额定载荷超限" in s["unsafe"]
               for s in result["segments"])
    # Opposite the B boom so that only the beam tip intersects the disk.
    case.obstacles = [(4.2,-1.85,.05)]
    result = analyze(case, Repo(db))
    assert result["clearance"]["pair"].startswith("B 吊梁 / 障碍物")


def test_independent_beam_export(tmp_path):
    from liftcalc.data.importer import build_db
    db = tmp_path/"independent.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack",db,"test")
    api = DesktopApi(Repo(db))
    r = api.calculate(dict(kind="rail.transfer", transfer=independent_input()))
    assert all(not s["unsafe"] and not s["unknown"] for s in r["segments"])
    assert "独立吊梁与四根垂直下索" in api.report(r["report_id"])
    assert "A 吊梁 P1、P2" in r["drawings"][2]["svg"]
    assert "B 吊梁 P3、P4" in r["drawings"][3]["svg"]
    for i,d in enumerate(r["drawings"]):
        fig = api._get(d["id"])[1]
        captions = [p for p in fig.primitives if isinstance(p,Text) and p.content]
        assert not any(overlaps(a.bbox(),b.bbox()) for a,b in combinations(captions,2))
        if i in (2,3,4):
            dots = [p for p in fig.primitives if isinstance(p,Circle) and p.filled and p.layer==LAYER_RIGGING]
            assert len(dots) == (4 if i==4 else 2)
            for p in dots:
                assert any(isinstance(s,Line) and s.layer==LAYER_RIGGING and s.x1==s.x2==p.cx
                           and s.y1==p.cy and s.y2>s.y1 for s in fig.primitives)


def beam_input(**kwargs):
    defaults = dict(length=12, width=3.8, mass=2, rating=20, envelope_radius_mm=40,
                    points=[[-4,-1.65,0],[4,-1.65,.2],[4,1.65,.5],[-4,1.65,-.2]])
    return {**defaults,**kwargs}


def test_beam_offsets_and_two_stage_moments(data):
    data["transfer"].update(lugs=[[-4,0],[4,0]], cg=[1,0,0],
        beam=beam_input(mass=1.5,center=[.2,0],cg=[-.2,0],lower_rigging=[.1,.3,.3,.1]))
    case=Transfer.model_validate(data["transfer"])
    state=case.beam_statics()
    assert len(state["lower"])==4
    assert [p["length"] for p in state["lower"]]==pytest.approx([2.5,2.3,2,2.7])
    assert sum(p["max_kn"] for p in state["lower"])>16*9.80665
    assert state["total"] == pytest.approx(18.3)
    assert state["demand"] == pytest.approx(16.8*case.factor)
    for axis in (0,1):
        moment=sum(p[axis]*18.3*f for p,f in zip(case.hooks,case.shares()))
        assert moment == pytest.approx(16*case.cg[axis]+1.5*case.beam.cg[axis]+sum(
            w*p[axis] for w,p in zip(case.beam.lower_rigging,case.beam.points)))
    case.beam.length=6
    with pytest.raises(ValueError,match="包络"):
        case.shares()
    case.beam.length=12
    case.lugs=((2,0),(5,0))
    with pytest.raises(ValueError,match="合成重心"):
        case.shares()
    case.lugs=((-4,.1),(5,.1))
    with pytest.raises(ValueError,match="偏离"):
        case.shares()


def test_four_offset_pins_each_have_a_vertical_sling(data):
    from liftcalc.drawing.transfer import beam_forces

    pins = [(-4.9,-1.65,-.6), (4.8,-1.7,.75), (3.3,1.7,.25), (-3.75,1.65,-.25)]
    data["transfer"].update(lugs=[[-5.6,0],[5.6,0]], cg=[1,0,0],
                            beam=beam_input(points=pins, rise=1.2))
    case = Transfer.model_validate(data["transfer"])
    state = case.beam_statics()
    fig = beam_forces(case, dict(beam=state, shares=case.shares(), loads=case.gross_loads(case.shares())))
    ropes = [p for p in fig.primitives if isinstance(p, Line) and p.layer == LAYER_RIGGING]
    dots = [(p.cx,p.cy) for p in fig.primitives if isinstance(p, Circle) and p.filled and p.layer == LAYER_RIGGING]
    assert len(ropes) == len(dots) == 4
    assert [(r.x1,r.y1) for r in ropes] == dots
    assert all(r.x1 == r.x2 and r.y2 > r.y1 for r in ropes)
    lengths = [p["length"] for p in state["lower"]]
    assert lengths == pytest.approx([3.3,1.95,2.45,2.95])
    scale = (ropes[0].y2-ropes[0].y1) / lengths[0]
    assert [r.y2-r.y1 for r in ropes] == pytest.approx([scale*d for d in lengths])


def test_four_lower_pins_require_clear_vertical_lines(data):
    obj=data["transfer"]
    obj["beam"]=beam_input()
    obj["beam"]["points"][0]=[-4,-1.51,.4]
    with pytest.raises(ValueError,match="包络触及"):
        Transfer.model_validate(obj).shares()
    obj["beam"]["points"][0]=[0,0,0]
    with pytest.raises(ValueError,match="穿过"):
        Transfer.model_validate(obj).shares()
    obj["beam"]["points"].pop()
    with pytest.raises(ValueError):
        Transfer.model_validate(obj)


@pytest.mark.parametrize("rating,category", [(None,"unknown"),(17,"unsafe"),(17.6,None)])
def test_beam_rating_and_hook_path(data,rating,category):
    data["transfer"].update(lugs=[[-4,0],[4,0]],beam=beam_input(rating=rating))
    case=Transfer.model_validate(data["transfer"])
    result=analyze(case,Repo(ROOT/"data/liftcalc.sqlite"),diagnostics=True)
    assert result["shares"] == pytest.approx((7/18,11/18))
    assert result["loads"] == pytest.approx([(w+.3)*1.1+.616 for w in (7,11)])
    for s in result["segments"]:
        for i,hook in enumerate(case.hooks):
            r=math.dist(world(case.pose((s["start"]+s["end"])/2),hook),case.cranes[i].center)
            assert s["radii"][i][0] <= r+1e-9 and s["radii"][i][1] >= r-1e-9
        issues=[key for key in ("unknown","unsafe") if any("平衡梁额定" in t for t in s[key])]
        assert issues == ([category] if category else [])


def test_rotating_beam_tip_alone_hits_obstacle(data):
    d=data["transfer"]
    d.update(start=(0,0,0),end=(0,0,90),waypoints=[],obstacles=[(5,5,.2)],
             beam=beam_input(length=15))
    for c,y in zip(d["cranes"],(-12,12)):
        c["center"]=(0,y)
    case=Transfer.model_validate(d)
    result=analyze(case,Repo(ROOT/"data/liftcalc.sqlite"),diagnostics=True)
    assert result["clearance"]["lower_m"]==0
    assert any("平衡梁与障碍物" in reason for s in result["segments"] for reason in s["unsafe"])
    assert all("吊物与障碍物" not in reason for s in result["segments"] for reason in s["unsafe"])
    d.update(auto_route=True,obstacles=[(7,0,.2)])
    failed=DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert failed["status"]=="unplanned" and "平衡梁" in failed["reasons"][0]


def test_shared_beam_planner_and_sheets(tmp_path):
    from liftcalc.data.importer import build_db
    db=tmp_path/"beam.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack",db,"test")
    data=json.loads((ROOT/"cases/rail-transfer-beam.json").read_text("utf8"))
    api=DesktopApi(Repo(db))
    result=api.calculate(data)
    assert result["status"]=="planned" and result["beam"]["status"]=="满足"
    assert all(not s["unsafe"] and not s["unknown"] for s in result["segments"])
    assert result["clearance"]["lower_m"] >= data["transfer"]["plan_clearance"]
    assert [sheet["kind"] for sheet in result["drawings"]]==["statics","trajectory","elevation-a","elevation-b","beam"]
    assert len(result["beam"]["lower"])==4
    assert all(f"P{i}" in result["drawings"][-1]["svg"] for i in range(1,5))
    assert "上吊点 UA 轨迹" in result["drawings"][1]["svg"]
    assert "共用平衡梁与两级静力分载" in api.report(result["report_id"])
    for i,d in enumerate(result["drawings"],1):
        assert f"{i}/5" in d["svg"]
        fig=api._get(d["id"])[1]
        captions=[p for p in fig.primitives if isinstance(p,Text) and p.content]
        assert not any(overlaps(a.bbox(),b.bbox()) for a,b in combinations(captions,2))


def test_split_and_transverse_equilibrium(data):
    case = Transfer.model_validate(data["transfer"])
    assert case.shares() == pytest.approx((.4,.6))
    case.cg = (1,.2,0)
    with pytest.raises(ValueError,match="偏离"):
        case.shares()
    case.cg = (5,0,0)
    with pytest.raises(ValueError,match="之间"):
        case.shares()


def test_automatic_charts_use_one_configuration_and_boom_for_the_whole_route(data):
    class ChartRepo:
        def model_capacity(self, _brand, _model):
            return [dict(config_name=config, boom_len=boom, radius=radius, rated_load=load)
                    for config, boom, radii, load in (
                        ("近幅工况", 15, (1, 6), 80),
                        ("远幅工况", 40, (6, 35), 80),
                        ("通用工况", 20, (1, 35), 8),
                        ("通用工况", 25, (1, 35), 22),
                        ("指定工况", 30, (1, 35), 8),
                        ("指定工况", 35, (1, 35), 16),
                    ) for radius in radii]

    left, right = data["transfer"]["cranes"]
    del left["config"], left["boom"], right["boom"]
    right["config"] = "指定工况"
    case = Transfer.model_validate(data["transfer"])
    selected, result = plan_transfer(case, ChartRepo(), diagnostics=True)
    assert [(c.config, c.boom) for c in selected.cranes] == [("通用工况", 25), ("指定工况", 35)]
    for segment in result["segments"]:
        assert segment["ratios"] == pytest.approx([result["loads"][0]/22, result["loads"][1]/16])
        assert not any("性能表" in reason or "负荷率" in reason
                       for reason in segment["unsafe"] + segment["unknown"])

    case.mass = 24
    selected, result = plan_transfer(case, ChartRepo(), diagnostics=True)
    assert (selected.cranes[1].config, selected.cranes[1].boom) == ("指定工况", 35)
    reason = "B 机起重性能表负荷率超限"
    first = next(segment for segment in result["segments"] if reason in segment["unsafe"])
    assert first["evidence"][reason]["progress"] == 0
    assert "16.00 t" in first["evidence"][reason]["text"]


def test_missing_manual_configuration_for_automatic_boom_reports_reason(data):
    crane = data["transfer"]["cranes"][0]
    crane.pop("boom")
    crane["config"] = "未收录工况"
    result = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert result["status"] == "unplanned"
    assert "A 机" in result["reasons"][0] and "未收录工况" in result["reasons"][0]


def test_dual_workbench_places_attribution_on_all_four_drawings(data):
    from io import BytesIO

    from docx import Document

    project, author = "双机抬吊上轨工程", "李工"
    data["meta"] = {"project": project, "author": author}
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    result = api.calculate(data)
    assert result["status"] == "planned" and len(result["drawings"]) == 4
    for drawing in result["drawings"]:
        svg = ElementTree.fromstring(api.render(drawing["id"], "svg")[0])
        texts = {node.text for node in svg.iter("{http://www.w3.org/2000/svg}text")}
        assert {project, author} <= texts
    html = api.report(result["report_id"])
    assert all(text in html for text in (project, author, "静力分载与起重机工况", "转运路径与分段校核"))
    assert html.count("data:image/svg+xml;base64,") == 4 and ".capacity.csv" not in html
    docx = Document(BytesIO(api.render(result["report_id"], "docx")[0]))
    assert len(docx.inline_shapes) == 4
    assert docx.sections[-1].page_width > docx.sections[-1].page_height


def test_mid_transfer_collision_and_exports(data, tmp_path):
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    data["transfer"]["obstacles"] = [[0, 0, .6]]
    case = Transfer.model_validate(data["transfer"])
    assert all(clearance(case,case.pose(t),case.obstacles[0]) > 0 for t in (0,1))
    result = api.calculate(data)
    segments = result["segments"]
    assert result["status"] == "planned"
    collision = "吊物与障碍物 1 禁入区接触或相交"
    blocked = next(s for s in segments if collision in s["unsafe"])
    witness = blocked["evidence"][collision]
    assert 0 < witness["progress"] < 1
    assert blocked["start"] <= witness["progress"] <= blocked["end"]
    assert clearance(case, case.pose(witness["progress"]), case.obstacles[0]) <= 0
    assert segments[0]["start"] == 0 and segments[-1]["end"] == 1
    assert all(a["end"] == b["start"] for a,b in zip(segments,segments[1:]))
    assert [drawing["kind"] for drawing in result["drawings"]] == [
        "statics", "trajectory", "elevation-a", "elevation-b",
    ]
    for index,(drawing,figure) in enumerate(zip(result["drawings"],sheets(case,result),strict=True)):
        captions = [item for item in figure.primitives if isinstance(item, Text) and item.content]
        assert not any(overlaps(a.bbox(),b.bbox()) for a,b in combinations(captions,2))
        for item in figure.primitives:
            if isinstance(item,(Line,Polyline)):
                for a,b in _edges(item):
                    assert not any(stroke_text_interval(a,b,caption,gap=.15) for caption in captions), item
        payload, name = api.render(drawing["id"], "dxf")
        path = tmp_path/name
        path.write_bytes(payload)
        doc = ezdxf.readfile(path)
        texts = [t.dxf.text for t in doc.modelspace().query("TEXT")]
        assert not any(word in t for t in texts for word in ("区间", "负荷率", "待核", "超限"))
        if index == 0:
            assert {"AG  6.00 m","BG  4.00 m","AB  10.00 m","A 吊钩中心离地高度 6.00 m","B 吊钩中心离地高度 6.00 m",
                    "吊物底面离地  1.00 m","L  12.00 m","B=3.00 m","主视图","俯视图","左视图 · 吊物端面"} <= set(texts)
            assert "点位坐标 / m" not in texts
        if index == 1:
            assert {"P0 起吊", "吊点 A 轨迹", "吊点 B 轨迹", "吊物形心轨迹"} <= set(texts)
            assert len({doc.layers.get(layer).rgb for layer in ("TRACE_CENTER", "TRACE_A", "TRACE_B")}) == 3
        assert doc.header["$INSUNITS"] == 4 and len(doc.modelspace().query("TEXT")) >= 6


def test_transfer_overload_reports_first_witness_and_chart(data):
    data["transfer"]["mass"] = 8
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    result = api.calculate(data)
    reason = "B 机起重性能表负荷率超限"
    first = next(s for s in result["segments"] if reason in s["unsafe"])
    witness = first["evidence"][reason]
    assert 0.65 < witness["progress"] < 0.75
    assert first["start"] <= witness["progress"] <= first["end"]
    assert all(detail in witness["text"] for detail in ("表列工作幅度 16 m", "6.23 t", "5.80 t", "107.3%", "80%"))


def test_unplanned_transfer_reports_blocked_pickup(data):
    case = data["transfer"]
    case.update(auto_route=True, obstacles=[[*case["start"][:2], .6]])
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    result = api.calculate(data)
    assert result["status"] == "unplanned"
    assert any("起吊" in reason and "障碍物 1 禁入区" in reason for reason in result["reasons"])
    html = api.report(result["report_id"])
    assert "未生成可用轨迹的原因" in html and "障碍物 1 禁入区" in html
    assert "poses" not in result and "drawings" not in result


def test_no_chart_cannot_pass_and_hook_overload_is_visible(data):
    case = Transfer.model_validate(data["transfer"])
    case.cranes[0].hook_rating = 1
    case.cranes[1].boom = 123
    result = analyze(case, Repo(ROOT/"data/liftcalc.sqlite"))
    assert all("A 机主吊钩组承载超限" in s["unsafe"] and "B 机工作幅度无性能表数据" in s["unknown"]
               for s in result["segments"])


def test_projected_boom_gap():
    assert segment_gap((0,0),(2,2),(0,2),(2,0)) == 0
    assert segment_gap((0,0),(1,0),(2,0),(4,0)) == 1

def test_waypoints_turn_car_through_short_gap(data):
    case = Transfer.model_validate(data["transfer"])
    repo = Repo(ROOT/"data/liftcalc.sqlite")
    assert abs(case.cranes[1].center[1]-case.cranes[0].center[1]) < case.length
    segments = analyze(case,repo)["segments"]
    assert {s["leg"] for s in segments} == {1,2,3,4}
    assert not any(msg.startswith(("吊物与A 机占地包络", "吊物与B 机占地包络"))
                   for s in segments for msg in s["unsafe"]+s["unknown"])
    case.waypoints = []
    assert any("吊物与A 机占地包络接触或相交" in s["unsafe"] for s in analyze(case,repo)["segments"])


def test_rotation_in_place_and_signed_turn(data):
    case = Transfer.model_validate(data["transfer"])
    case.start = case.end = (0,0,0)
    case.waypoints = [(0,0,-270)]
    assert case.pose(.25)[2:] == pytest.approx((-.70710678,-.70710678))
    assert case.pose(.5)[:2] == (0,0)

def test_oriented_footprint_and_boom():
    box = Box((0,0),8,2,90)
    assert box.segment_distance((-1,3),(2,3)) == 0
    assert box.segment_distance((3,-1),(3,1)) == pytest.approx(2)
    assert box.distance(Box((3,0),2,2,0)) == pytest.approx(1)
    assert box.separation((0,3,1,0),.5,.5) < 0


def test_plan_without_stations_or_waypoints():
    data = json.loads((ROOT/"cases/rail-transfer-demo.json").read_text("utf8"))
    case = Transfer.model_validate(data["transfer"])
    result = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert result["poses"][0] == case.start and result["poses"][-1] == case.end
    assert len(result["poses"]) > 2 and result["stations"][0] != result["stations"][1]
    # The solver may straighten in the throat; check passage and peak radii.
    assert any(abs(p[2]-case.start[2]) > 30 for p in result["poses"])
    for i in (0, 1):
        assert max(s["radii"][i][1] for s in result["segments"]) < 13
    assert not any("相交" in m or "净距" in m for s in result["segments"] for m in s["unsafe"]+s["unknown"])
    assert any(s["unsafe"] for s in result["segments"])  # demo overload must remain visible


def test_blocked_endpoint_and_fixed_stations(data):
    case = Transfer.model_validate(data["transfer"])
    case.auto_route = True
    case.waypoints = []
    repo = Repo(ROOT/"data/liftcalc.sqlite")
    path,_ = plan_transfer(case,repo)
    assert path.cranes == case.cranes and path.waypoints
    case.obstacles = [(*case.start[:2],1)]
    with pytest.raises(ValueError,match="未找到"):
        plan_transfer(case,repo)


def test_legacy_exclusion_becomes_enclosing_square(data):
    for cr in data["transfer"]["cranes"]:
        del cr["footprint_length"],cr["footprint_width"]
        cr["exclusion"] = 3
    case = Transfer.model_validate(data["transfer"])
    assert case.cranes[0].footprint_length == case.cranes[0].footprint_width == 6

def test_master_hook_crosses_bearing_wrap_without_full_turn(data):
    case = Transfer.model_validate(data["transfer"])
    crane = case.cranes[0]
    lug = case.lugs[0]
    def body_pose(radius,azimuth,yaw):
        angle = math.radians(azimuth)
        rad = math.radians(yaw)
        dx,dy = world((0,0,math.cos(rad),math.sin(rad)),lug)
        return (crane.center[0]+radius*math.cos(angle)-dx,
                crane.center[1]+radius*math.sin(angle)-dy,yaw)
    start,end = body_pose(8,175,38),body_pose(12,-175,15)
    mid = interpolate_hook(crane,lug,start,end,.5)
    assert mid == pytest.approx(body_pose(10,180,26.5))
    assert interpolate_hook(crane,lug,start,end,1) == pytest.approx(end)

def test_optional_drawing_heights_change_sheets_without_affecting_transfer_checks(data):
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    data["transfer"].pop("bottom")
    for crane in data["transfer"]["cranes"]:
        crane.pop("sling_height")
    baseline = api.calculate(data)
    assert baseline["status"] == "planned"
    assert "A 吊钩中心离地高度 6.00 m" in baseline["drawings"][0]["svg"]
    a,b = data["transfer"]["cranes"]
    a.update(sling_height=1.75, verified_height=6.0)
    b.update(sling_height=3.0, verified_height=6.0)
    result = api.calculate(data)
    for key in ("shares", "loads", "segments", "stations", "poses", "clearance"):
        assert result[key] == baseline[key]
    sheet = result["drawings"][0]["svg"]
    assert "A 吊钩中心离地高度 5.75 m" in sheet and "B 吊钩中心离地高度 7.00 m" in sheet
    _, _, left, right = result["drawings"]
    assert "车尾距未核实" in left["svg"] and "车尾距未核实" in right["svg"]
    assert "A 吊钩中心  H=5.75 m" in left["svg"] and "B 吊钩中心" not in left["svg"]
    assert "B 吊钩中心  H=7.00 m" in right["svg"] and "A 吊钩中心" not in right["svg"]
    assert "A 机分担的吊物质量 6.40 t" in left["svg"] and "B 机分担的吊物质量 9.60 t" in right["svg"]


def test_statics_aligns_three_load_projections_with_diagonal_lugs(data):
    case = Transfer.model_validate(data["transfer"])
    case.width,case.height = 3.4,2.6
    case.lugs = ((-5, -.7), (5, .7))
    case.cg = (.5, .07, .2)
    corners = [(x*case.length/2,y*case.width/2) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    figure = statics(case, {"shares":case.shares()}, corners)
    scale = figure.meta["scale"]
    rectangles = [item_bbox(item) for item in figure.primitives
                  if isinstance(item, Polyline) and item.closed and item.layer == LAYER_OUTLINE]
    def view(width, height):
        return next(rect for rect in rectangles
                    if (rect[2]-rect[0],rect[3]-rect[1]) == pytest.approx((width*scale,height*scale)))
    front = view(case.length,case.height)
    top = view(case.length,case.width)
    end = view(case.width,case.height)
    assert front[0::2] == top[0::2]
    assert front[1::2] == end[1::2]
    assert top[3]-top[1] == pytest.approx(end[2]-end[0])
    assert top[3] < front[1] and front[2] < end[0]


@pytest.mark.parametrize("offset", [0.0, 0.5])
def test_elevations_project_cargo_end_and_only_one_crane_at_pickup(data, offset):
    case = Transfer.model_validate(data["transfer"])
    case.start = (13, -6, 90)
    case.end = (16, 7, 0)
    case.waypoints = []
    case.lugs = ((-5, -offset), (5, offset))
    case.cg = (0, 0, 0)
    pose = case.pose(0)
    stations = (-11-offset, 11+offset)
    for crane, lug, y in zip(case.cranes, case.lugs, stations):
        crane.center = world(pose, (lug[0]+4*offset, y))
    radius = math.hypot(11,4*offset)
    result = analyze(case, Repo(ROOT/"data/liftcalc.sqlite"))

    for side in range(2):
        tag, other = "AB"[side], "BA"[side]
        figure = crane_elevation(case, result, side)
        scale = figure.meta["scale"]
        texts = {item.content for item in figure.primitives if isinstance(item, Text)}
        assert {"吊物端面", "短边 3.00 m", "吊物高度 3.00 m", f"吊点 {tag}", f"{tag} 机占地包络投影"} <= texts
        assert all(f"吊点 {other}" not in text and f"{other} 机占地" not in text for text in texts)
        assert any("P0 起吊" in text for text in texts)
        assert any(text.startswith(f"起吊工作幅度 R={radius:.2f} m") for text in texts)
        assert any("车尾距未核实" in t for t in texts)
        assert not any(t.startswith(("d=", "d≈")) for t in texts)
        assert {"吊索", "起升钢丝绳"} <= texts
        assert not any(isinstance(item, Polyline) and item.layer in (LAYER_TRACE_A,LAYER_TRACE_B)
                       for item in figure.primitives)
        lugs = [item for item in figure.primitives if isinstance(item, Circle) and item.r == .85]
        assert len(lugs) == 1
        body = next(item for item in figure.primitives if isinstance(item, Polyline) and item.closed
                    and len(item.points) == 4 and min(y for _, y in item.points) < lugs[0].cy
                    and max(y for _, y in item.points) == pytest.approx(lugs[0].cy))
        xs = [x for x, _ in body.points]
        center = (min(xs) + max(xs))/2
        assert max(xs) - min(xs) == pytest.approx(case.width * scale)
        assert lugs[0].cx == pytest.approx(center-case.lugs[side][1]*scale)
        pivot_z = lugs[0].cy + (HINGE_H-case.bottom-case.height)*scale
        pivots = [item.cx for item in figure.primitives if isinstance(item, Circle) and item.r == 1.2
                  and item.cy == pytest.approx(pivot_z)]
        assert pivots == pytest.approx([center-stations[side]*scale])
        wheel_y = lugs[0].cy + (WHEEL_R-case.bottom-case.height)*scale
        wheels = [item for item in figure.primitives if isinstance(item, Circle)
                  and item.r == pytest.approx(WHEEL_R*scale) and item.cy == pytest.approx(wheel_y)]
        assert len(wheels) == 4
        hook_y = lugs[0].cy + case.cranes[side].sling_height*scale
        red_lines = [item for item in figure.primitives if isinstance(item, Line) and item.layer == LAYER_RIGGING]
        assert any((line.x1,line.y1,line.x2,line.y2) == pytest.approx((lugs[0].cx,lugs[0].cy,lugs[0].cx,hook_y))
                   for line in red_lines)
        strands = sorted(line.x1 for line in red_lines if line.x1 == pytest.approx(line.x2)
                         and min(line.y1,line.y2) > hook_y and abs(line.y2-line.y1) > 5*scale)
        assert len(strands) == 2
        assert strands[1]-strands[0] == pytest.approx(2*LIFT_SHEAVE_RADIUS*scale*11/radius)
        pivot_x = pivots[0]
        radial = (case.lugs[side][1]-stations[side])/radius
        ground = lugs[0].cy-(case.bottom+case.height)*scale
        drum_x, drum_y = pivot_x-radial*MAIN_WINCH[0]*scale, ground+MAIN_WINCH[1]*scale
        assert any(math.hypot((x-drum_x)/(radial*scale),(y-drum_y)/scale) == pytest.approx(MAIN_WINCH_RADIUS)
                   for line in red_lines for x,y in ((line.x1,line.y1),(line.x2,line.y2)))


def test_each_carrier_uses_its_own_dimension_chain(data):
    case = Transfer.model_validate(data["transfer"])
    pose = case.pose(0)
    for crane, model, side in zip(case.cranes, ("STC1200T7", "STC2400C8PHEV"), (-1,1)):
        crane.brand, crane.model = "三一", model
        crane.center = world(pose, (0, side*10))
    case.cranes[0].config = "全配重36.2t·支腿全伸·360°·巴西缓速器版"
    case.cranes[1].config = "全配重71t·支腿全伸7.7×8.3m·360°·配重后移R"
    for i, rear in enumerate((4.372,4.679)):
        fig = crane_elevation(case, {"shares":[.4,.6], "loads":[8,12]}, i)
        texts = [t.content for t in fig.primitives if isinstance(t, Text)]
        assert f"d={10-case.width/2-rear:.3f} m" in texts
        assert any(f"车尾距 {rear} m" in t for t in texts)
    case.cranes[0].model = "unknown"
    fig = crane_elevation(case, {"shares":[.4,.6], "loads":[8,12]}, 0)
    texts = [t.content for t in fig.primitives if isinstance(t, Text)]
    assert any("车尾距未核实" in t for t in texts)
    assert not any(t.startswith(("d=", "d≈")) for t in texts)


def test_clearance_threshold_uses_station_edges(data):
    case = Transfer.model_validate(data["transfer"])
    case.start = case.end = (0,0,90)
    case.waypoints = []
    for c,y in zip(case.cranes,(-12,12)):
        c.center = (0,y)
        c.footprint_length,c.footprint_width = 4,2
    case.obstacles = [(2.75,-12,.5)]
    case.plan_clearance = .3
    repo = Repo(ROOT/"data/liftcalc.sqlite")
    info = analyze(case,repo)
    assert info["clearance"] == dict(lower_m=.25,pair="A 机占地包络 / 障碍物 1 禁入区",leg=1,start=0,end=1)
    assert "A 机占地包络 / 障碍物 1 禁入区 水平净距不足" in info["segments"][0]["unsafe"]
    case.auto_route = True
    with pytest.raises(ValueError,match="净距"):
        plan_transfer(case,repo)
    case.plan_clearance = .25
    path,info = plan_transfer(case,repo)
    assert info["clearance"]["lower_m"] >= case.plan_clearance


def test_planner_prefers_verified_then_pending_then_known_failure():
    def rank(unsafe,unknown,ratio,**options):
        return candidate_rank([dict(unsafe=unsafe,unknown=unknown,ratios=[ratio],
                                    radii=[(5,6),(5,6)])],1,5,**options)
    assert rank([],[],.75) < rank([],["缺表"],None) < rank(["超限"],[],.85)
    assert (rank(["超限"],[],.85,prefer_chart_coverage=True)
            < rank([],["A 机工作幅度无性能表数据"],None,prefer_chart_coverage=True))


def test_overload_pruning_requires_unavoidable_failures_as_well_as_a_worse_radius(data):
    case = Transfer.model_validate(data["transfer"])
    capacities_below_load = ((0, 50), (4, 4))
    capacities_above_load = ((0, 50), (20, 20))
    loads = (8, 8)
    incumbent = (2, 2, 0, 8.0)
    assert dominated_overload(case.route, case, loads, [capacities_below_load]*2, incumbent)
    assert not dominated_overload(case.route, case, loads,
                                  [capacities_below_load, capacities_above_load], incumbent)
    assert not dominated_overload(case.route, case, loads, [capacities_below_load]*2, (2, 2, 0, 50.0))


def test_lattice_certifies_two_radius_caps_and_rejects_unreachable_endpoint():
    data = json.loads((ROOT/"cases/rail-transfer-demo.json").read_text("utf8"))["transfer"]
    case = Transfer.model_validate(data)
    case.auto_stations = False
    case.mass, case.cg = 6, (0,0,0)
    for crane,y in zip(case.cranes,(-5.5,5.5)):
        crane.center, crane.radius_limit = (0,y), 13
    repo = Repo(ROOT/"data/liftcalc.sqlite")
    path, info = plan_transfer(case, repo)
    assert path.cranes == case.cranes
    for s in info["segments"]:
        assert all(upper <= 13 for _, upper in s["radii"])
        assert not s["unknown"] and not s["unsafe"]
    case.cranes[1].radius_limit = 10
    with pytest.raises(ValueError, match="幅度上限"):
        plan_transfer(case, repo)


def test_one_metre_gap_with_locked_stations():
    data = json.loads((ROOT/"cases/rail-transfer-1m-clearance.json").read_text("utf8"))
    result = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite")).calculate(data)
    assert [tuple(s["center"]) for s in result["stations"]] == [(0,-5.5), (0,5.5)]
    # Before adjusting turns the same stations gave 1.010722 m and 20 legs.
    assert result["clearance"]["lower_m"] >= 1.15
    assert len(result["poses"])-1 < 20
    assert result["poses"][0] == (-11,0,90) and result["poses"][-1] == (11,0,90)
    for s in result["segments"]:
        assert not s["unknown"] and not s["unsafe"]
        assert all(ratio <= 4.246/5.8 + 1e-12 for ratio in s["ratios"])
        assert all(upper <= 15.06 for _,upper in s["radii"])


def test_clearance_adjustment_preserves_pending_or_failed_result(data):
    from liftcalc.crane.transfer_search import improve_clearance

    case = Transfer.model_validate(data["transfer"])
    case.cranes[0].boom = 123
    repo = Repo(ROOT/"data/liftcalc.sqlite")
    for mass in (2, 60):
        case.mass = mass
        result = analyze(case, repo)
        assert any("A 机工作幅度无性能表数据" in s["unknown"] for s in result["segments"])
        if mass == 60:
            assert any(s["unsafe"] for s in result["segments"])
        path, checked = improve_clearance(case, result, repo, {})
        assert path is case and checked is result
