"""Regression coverage for the CAD sheets, static balance and supplementary checks."""
import json
import math
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from docx import Document

from liftcalc.api import LiftApi
from liftcalc.core.errors import InputError
from liftcalc.data.importer import build_db
from liftcalc.data.repo import Repo
from liftcalc.drawing.primitives import Text
from liftcalc.drawing.rigging import single_sheets
from liftcalc.drawing.sheet import overlaps
from liftcalc.services.calc import run_case

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    dest = tmp_path_factory.mktemp("sheets")/"lift.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack",dest,"test")
    return Repo(dest)


def sample(beam=False):
    name = "single-spreader" if beam else "single"
    c = json.loads((ROOT/f"cases/{name}.json").read_text("utf8"))
    if beam:
        c["load"]["spreader"]["upper_span_m"] = 4
    else:
        c["load"]["equal_legs"] = True
    return c


@pytest.mark.parametrize("x,y,z",[(0,0,0),(.4,-.2,.6),(-.9,.8,-1)])
def test_pose_equilibrium_and_clearance(repo,x,y,z):
    c = sample()
    c["load"].update(leg_length_m=7,cg=dict(x=x,y=y,z=z))
    result = run_case(c,repo)
    s = result.aux["load"]
    p = s["pose"]
    assert p["apex"][:2] == pytest.approx(p["cg"][:2])
    assert p["tilt"] == pytest.approx(math.degrees(math.atan2(math.hypot(x,y),math.sqrt(49-11.25)+1.25-z)))
    assert p["dx"]*x<=0 and p["dy"]*y<=0
    forces = [0.,0.,0.]
    for leg in s["slings"]:
        assert math.dist(leg["point"],p["apex"]) == pytest.approx(7)
        assert leg["equilibrium_min_kn"]<=leg["force_t"]*9.80665<=leg["equilibrium_max_kn"]
        for i in range(3):
            forces[i] += leg["force_t"]*(p["apex"][i]-leg["point"][i])/7
    assert forces == pytest.approx([0,0,c["payload"]])
    main,detail = single_sheets(result)
    assert main.meta["load_bottom"] == pytest.approx(s["clearance_m"])
    assert detail.meta["code"]=="S-02"
    assert s["hook_height_m"]==pytest.approx(p["apex"][2]-min(v[2] for v in p["corners"])+s["clearance_m"])


def test_invalid_and_over_angle(repo):
    c = sample()
    c["load"]["leg_length_m"] = 3
    with pytest.raises(InputError):
        run_case(c,repo)
    c["load"]["leg_length_m"] = 6
    assert not run_case(c,repo).aux["capability"]["ok"]
    c["load"]["sling_height_m"] = 6
    with pytest.raises(InputError):
        run_case(c,repo)


def test_upper_and_lower_balance_and_legacy(repo):
    c = sample(True)
    s = run_case(c,repo).aux["load"]
    assert len(s["slings"])==2
    assert sum(leg["force_t"]*math.cos(math.radians(leg["angle_deg"])) for leg in s["slings"])==pytest.approx(10.8)
    assert sum(pin["force_kn"] for pin in s["spreader"]["lower"])==pytest.approx(98.0665)
    assert s["included_angle_deg"]==pytest.approx(60)
    del c["load"]["spreader"]["upper_span_m"]
    assert len(run_case(c,repo).aux["load"]["slings"])==4


def test_legacy_survey_does_not_affect_new_calculations(repo):
    c = sample(True)
    baseline = run_case(c,repo)
    c["review"] = {"survey":{"obstacles":[dict(name="平台",start=7,width=3,base=0,height=4,clearance=1)]}}
    result = run_case(c,repo)
    assert result.aux["capability"] == baseline.aux["capability"]
    assert not result.aux.get("review")
    assert "survey" not in result.aux["case"]["review"]
    assert "survey" in c["review"]


def test_legacy_gear_does_not_change_capacity_or_tensions(repo):
    c = sample(True)
    baseline = run_case(c,repo)
    spec = dict(name="旧索具",factor=1.3,rope=1,shackle=1,pin=41,hole=40,jaw=54,plate=55)
    c["review"] = {"gear":spec, "upper":spec}
    result = run_case(c,repo)
    assert result.aux["capability"] == baseline.aux["capability"]
    assert result.aux["load"] == baseline.aux["load"]
    assert not result.aux.get("review")
    assert set(result.aux["case"]["review"]) == {"supports"}
    assert [f.meta["code"] for f in single_sheets(result)] == ["S-01","S-02","S-03"]


def test_review_failures_and_export(repo):
    c = sample(True)
    c["review"] = dict(
        supports=dict(span_x=6,span_y=7,pad_x=2,pad_y=2,area=3,allowable=100,reactions=[100,311,142,105]),
        gear=dict(name="试验索",factor=1.3,rope=10,shackle=12,pin=41,hole=40,jaw=54,plate=55),
        survey=dict(obstacles=[dict(name="平台",start=7,width=3,base=0,height=4,clearance=1)]))
    api = LiftApi(repo)
    data = api.calculate(c)
    token = data["id"]
    assert not data["cap"]["ok"]
    html = api.report(token)
    assert "R2 平均压力" in html
    for retired in ("吊索超限","销孔过小","开口不足","S-05","试验索"):
        assert retired not in html
    for d in data["drawings"]:
        assert all(term not in d["svg"] for term in ("卸扣号","选型控制","S-05"))
    assert "S-06" not in html and "障碍物与立面投影净距" not in html
    assert [d["code"] for d in data["drawings"]]==[f"S-0{i}" for i in range(1,5)]
    for d in data["drawings"][1:]:
        fig = api._get(d["id"])[1]
        texts = [o for o in fig.primitives if isinstance(o,Text) and o.content]
        for j,a in enumerate(texts):
            for b in texts[j+1:]:
                assert not overlaps(a.bbox(),b.bbox(),margin=-.01),(d["code"],a,b)
    assert len(Document(BytesIO(api.render(token,"docx")[0])).inline_shapes)==4
    with ZipFile(BytesIO(api.render(token,"zip")[0])) as files:
        assert len(files.namelist())==12
        assert files.testzip() is None
        assert sum(name.endswith(".dxf") for name in files.namelist())==4
