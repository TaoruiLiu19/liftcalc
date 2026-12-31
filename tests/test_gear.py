import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from liftcalc.api import LiftApi
from liftcalc.core.errors import InputError
from liftcalc.data.importer import build_db
from liftcalc.data.repo import Repo
from liftcalc.lifting.gear import catalogue
from liftcalc.services.calc import run_case

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    dest = tmp_path_factory.mktemp("gear")/"lift.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack",dest,"test")
    return Repo(dest)


ITEM = dict(name="测试钢丝绳", mass_kg=25, swl_t=12)


def sample(kind="large", count=1, basket=False, direction="x"):
    case=json.loads((ROOT/"cases/single-spreader.json").read_text("utf8"))
    x,y= (2.4,1.5) if direction=="x" else (1.2,3)
    load=case["load"]
    load["cg"]=dict(x=0,y=0,z=0)
    beam=load["spreader"]
    beam.update(rise_m=3,layout=dict(kind=kind,count=count,direction=direction,
                connection="basket" if basket else "surface",length_m=6 if direction=="x" else 3,
                width_m=(3.2 if direction=="x" else 6.2) if kind=="frame" else .3,
                height_m=.3,lower_span_m=x*2,spacing_m=y*2))
    beam["points"]=[dict(x=a if direction=="x" else b,y=b if direction=="x" else a,z=1.25)
                    for a,b in ((x,y),(-x,y),(x,-y),(-x,-y))]
    if kind!="frame":
        beam["upper_span_m"]=1.5*x
    return case


def test_catalogue(tmp_path):
    file=tmp_path/"gear.json"
    assert not catalogue(file)
    entries=[dict(id="1",**ITEM)]
    assert catalogue(file,entries)==catalogue(file)==entries
    with pytest.raises(ValidationError):
        catalogue(file,[dict(entries[0],swl_t=0)])
    with pytest.raises(InputError):
        catalogue(file,entries*2)
    assert catalogue(file)==entries
    assert catalogue(file,[])==[]


@pytest.mark.parametrize("kind,count,direction",[("frame",1,"x"),("large",1,"x"),("small",1,"x"),
                                                 ("frame",1,"y"),("large",1,"y"),
                                                 ("small",1,"y"),("small",2,"x"),("small",2,"y")])
@pytest.mark.parametrize("basket",[False,True])
def test_layout_and_reports(repo,kind,count,basket,direction):
    case=sample(kind,count,basket,direction)
    case["load"]["gear"]={key:ITEM for key in ["U1","T1"]+(["B1"] if basket else [])}
    api=LiftApi(repo)
    out=api.calculate(case)
    summary=out["load"]
    assert len(summary["slings"])==(4 if count==2 or kind=="frame" else 2)
    assert len(summary["spreader"]["bars"])==count
    assert len(summary["spreader"].get("bands",[]))==2*int(basket)
    assert out["cap"]["required"]==pytest.approx(10+.616+(.3+.8+.025*(2+basket))*1.1)
    assert len(out["drawings"])==3
    beam=summary["spreader"]
    assert beam["layout"]["direction"]==direction
    if direction=="y":
        assert "横向" in beam["label"]
        assert summary["slings"][0]["y"] == pytest.approx(
            (beam["layout"]["length_m"] if kind=="frame" else beam["upper_span_m"])/2)
        assert beam["joins"][0][1]==pytest.approx(1.2)
        assert "吊梁受力侧视图" in [p.content.split(" · ")[0] for p in
            api._get(out["drawings"][2]["id"])[1].primitives if hasattr(p,"content")]
        if basket:
            assert beam["bands"][0]["length"]==pytest.approx(11)
        if kind=="large":
            assert beam["joins"][0]==beam["joins"][2]
            assert beam["joins"][0][0]==pytest.approx(0)
        if kind=="frame":
            assert summary["slings"][0]["x"]==pytest.approx(3.1)
    if count==2:
        assert summary["balance_issue"] and not out["cap"]["ok"]
        assert summary["gear"]["rows"][0]["demand_t"] is None
        assert "当前布置未平衡" in summary["gear"]["pending_reason"]
    else:
        assert "balance_issue" not in summary
        assert summary["gear"]["rows"][0]["demand_t"]>0
    report=api.report(out["id"])
    assert "测试钢丝绳" in report
    assert "梁底至货物上表面净高（按下挂点平面）" in report
    assert "上段高度（梁上吊点至钩心）" in report


def test_direct_swl(repo):
    c=sample()
    del c["load"]["spreader"]
    c["load"]["equal_legs"]=True
    c["load"]["gear"]={"S1":dict(ITEM,swl_t=1),"S2":ITEM}
    result=run_case(c,repo)
    assert result.aux["load"]["gear"]["mass_t"]==.05
    assert "未选规格 S3、S4" in result.aux["load"]["gear"]["pending_reason"]
    assert not result.aux["capability"]["ok"]
    assert "S1" in result.aux["capability"]["explanation"]
    assert result.aux["load"]["gear"]["rows"][1]["status"]=="静力未超限"
    c["load"]["gear"]={"U1":ITEM}
    with pytest.raises(InputError):
        run_case(c,repo)


@pytest.mark.parametrize("direction",["x","y"])
@pytest.mark.parametrize("basket",[True,False])
@pytest.mark.parametrize("hook",[None,6])
def test_symmetric_free_bars(repo,direction,basket,hook):
    import math
    c=sample("small",2,basket,direction)
    c["load"]["sling_height_m"]=hook
    c["load"]["spreader"]["layout"]["auto_spacing"]=True
    s=run_case(c,repo).aux["load"]
    assert "balance_issue" not in s
    beam=s["spreader"]
    assert beam["layout"]["upper_spacing_m"] < beam["layout"]["spacing_m"]
    assert len(s["slings"])==len(beam["lower"])==4
    for top,bot in zip(s["slings"],beam["lower"],strict=True):
        assert top["force_t"]*math.cos(math.radians(top["angle_deg"]))==pytest.approx(2.7)
        assert bot["force_kn"]*math.cos(math.radians(bot["angle_deg"]))==pytest.approx(2.5*9.80665)


def test_gear_word_and_drawing_export(repo):
    from io import BytesIO
    from zipfile import ZipFile
    from docx import Document
    from liftcalc.drawing.primitives import Text
    from liftcalc.drawing.sheet import overlaps
    c=sample("small",2,True)
    c["load"]["spreader"]["layout"]["auto_spacing"]=True
    c["load"]["gear"]={f"{key}{n+1}":ITEM for key,size in (("U",4),("T",4),("B",2)) for n in range(size)}
    api=LiftApi(repo)
    result=api.calculate(c)
    assert result["load"]["gear"]["mass_t"]==.25
    assert len(result["load"]["gear"]["rows"])==10
    assert result["load"]["gear"]["pending"]
    assert "托底带 B1、B2" in result["load"]["gear"]["pending_reason"]
    token=result["id"]
    doc=Document(BytesIO(api.render(token,"docx")[0]))
    assert any(ITEM["name"] in cell.text for t in doc.tables for row in t.rows for cell in row.cells)
    with ZipFile(BytesIO(api.render(token,"zip")[0])) as archive:
        assert archive.testzip() is None and len(archive.namelist())==9
    for sheet in result["drawings"][1:]:
        labels=[o for o in api._get(sheet["id"])[1].primitives if isinstance(o,Text) and o.content]
        for j,a in enumerate(labels):
            for b in labels[j+1:]:
                assert not overlaps(a.bbox(),b.bbox(),margin=-.01),(sheet["code"],a,b)


def test_lower_angle_and_clearance(repo):
    c=sample()
    c["load"]["spreader"]["rise_m"]=1
    result=run_case(c,repo)
    assert not result.aux["capability"]["ok"]
    assert "共孔下索" in result.aux["capability"]["explanation"]
    for p in c["load"]["spreader"]["points"]:
        p["z"]=0
        p["y"]*=1.1
    with pytest.raises(InputError,match="顶边"):
        run_case(c,repo)


def test_transverse_frame_checks_both_cargo_axes(repo):
    for dim,value in (("length_m",2.2),("width_m",5.8)):
        case=sample("frame",direction="y")
        case["load"]["spreader"]["layout"][dim]=value
        with pytest.raises(InputError,match="框架梁外形"):
            run_case(case,repo)


def transfer_case(name):
    case=json.loads((ROOT/f"cases/rail-transfer-{name}.json").read_text("utf8"))
    t=case["transfer"]
    t["auto_stations"]=t["auto_route"]=False
    for i,c in enumerate(t["cranes"]):
        c["center"]=[0,(-1 if i==0 else 1)*8]
    return case


@pytest.mark.parametrize("name,upper",[("demo",("SA","SB")),("beam",("UA","UB")),
                                        ("independent",("UA1","UA2","UB1","UB2"))])
def test_transfer_gear_mass_and_swl(repo,name,upper):
    from liftcalc.crane.transfer import Transfer
    raw=transfer_case(name)
    t=raw["transfer"]
    baseline=Transfer.model_validate(t)
    keys=list(upper)+(["T1","T2","T3","T4"] if baseline.beam else [])
    t["gear"]={k:ITEM for k in keys}
    t["gear"][keys[-1]]=dict(ITEM,swl_t=.1)
    case=Transfer.model_validate(t)
    assert case.suspended_mass==pytest.approx(baseline.suspended_mass+(.1 if case.beam else 0))
    assert case.upper_masses==pytest.approx([m+.025*len(upper)/2 for m in baseline.upper_masses])
    if case.beam:
        assert case.lower_masses==pytest.approx([.075]*4)
    assert sum(case.gross_loads(case.shares()))==pytest.approx(
        sum(baseline.gross_loads(baseline.shares()))+.025*len(keys)*case.factor)
    api=LiftApi(repo)
    result=api.calculate(raw)
    rows={r["slot"]:r for r in result["gear"]["rows"]}
    assert set(rows)==set(keys)
    assert result["gear"]["mass_kg"]==25*len(keys)
    assert rows[keys[-1]]["status"]=="超限"
    assert all(any(keys[-1]+" 索具 SWL 超限" in m for m in s["unsafe"]) for s in result["segments"])
    if case.independent:
        assert rows["UA2"]["demand_t"]==pytest.approx(result["beam"]["bars"][0]["upper_kn"]/9.80665)
        assert rows["T4"]["demand_t"]==pytest.approx(result["beam"]["lower"][3]["top_kn"]/9.80665)
    elif case.beam:
        assert rows["T4"]["demand_t"]==pytest.approx(result["beam"]["lower"][3]["max_kn"]/9.80665+.075)
    else:
        assert rows["SA"]["demand_t"]==pytest.approx(6.4)
    html=api.report(result["report_id"])
    assert ITEM["name"] in html and "索具 SWL 超限" in html


def test_transfer_incomplete_and_wrong_slots(repo):
    from liftcalc.crane.transfer import Transfer
    raw=transfer_case("independent")
    t=raw["transfer"]
    t["beam"]["bars"][0]["upper_span"]=0
    t["gear"]={"UA1":ITEM}
    with pytest.raises(ValidationError,match="UA1"):
        Transfer.model_validate(t)
    t["gear"]={"UA":ITEM}
    result=LiftApi(repo).calculate(raw)
    assert len(result["gear"]["rows"])==7
    assert all(any("UB1 未选" in m for m in s["unknown"]) for s in result["segments"])
    assert result["gear"]["rows"][0]["demand_t"]==pytest.approx(result["beam"]["bars"][0]["support"])


def test_transfer_gear_survives_no_route(repo):
    raw=transfer_case("demo")
    t=raw["transfer"]
    t.update(auto_stations=True,auto_route=True,obstacles=[[*t["start"][:2],1]],
             gear={"SA":dict(ITEM,swl_t=1)})
    api=LiftApi(repo)
    result=api.calculate(raw)
    assert result["status"]=="unplanned"
    assert result["gear"]["rows"][0]["status"]=="超限"
    assert ITEM["name"] in api.report(result["report_id"])
