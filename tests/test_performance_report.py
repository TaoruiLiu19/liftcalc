"""End-to-end load-chart provenance, envelope bins and report rendering."""
import json
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from liftcalc.api import LiftApi
from liftcalc.crane.chart import select_chart, trace_transfer
from liftcalc.data.importer import build_db
from liftcalc.data.repo import Repo
from liftcalc.report.content import Table, performance_citation
from liftcalc.report.performance import appendices, dual_section

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    path = tmp_path_factory.mktemp("charts") / "data.sqlite"
    build_db(ROOT / "src/liftcalc/data/pack", path, "performance")
    return Repo(path)


def case(name="single"):
    return json.loads((ROOT / f"cases/{name}.json").read_text("utf8"))


def test_single_snapshot_and_word_styles(repo):
    api = LiftApi(repo)
    key = api.calculate(case())["id"]
    html = api.report(key)
    assert "支腿全伸，侧方/后方作业" in html and "《徐工70~500吨汽车吊参数表》第 1 页" in html
    assert "相邻内档" in html and "相邻外档" in html and "101.35%" in html
    assert html.count('class="matrix"') == 1 and '<td class="chosen">15.5</td>' in html
    word = Document(BytesIO(api.render(key, "docx")[0]))
    matrix = next(t for t in word.tables if t.cell(0, 0).text == "幅度 / m")
    assert len(matrix.rows) == 23 and len(matrix.columns) == 8
    cells = [c.text for c in matrix._cells]
    assert sum(c != "—" for c in cells) == 77 + 22 + 8
    assert "134E63" in matrix.cell(9, 4)._tc.xml and matrix.cell(9, 4).text == "15.5"
    assert "tblHeader" in matrix.rows[0]._tr.xml


def test_outward_bin_and_unsuccessful_case(repo):
    api = LiftApi(repo)
    data = case()
    data.pop("load")
    data.update(config="主臂25.98m", target_radius=9.2)
    html = api.report(api.calculate(data)["id"])
    assert "指定工作幅度 9.2 m，按表列幅度 10 m" in html and "15.5" in html
    data["payload"] = 100
    html = api.report(api.calculate(data)["id"])
    assert "附表仅供复核" in html and 'class="chosen"' not in html
    assert 'class="matrix"' in html


def test_equal_boom_different_codes_are_separate(repo):
    key = ("徐工", "XCT100_1")
    charts = []
    for tag, code, expected in (("A", "00100", 100), ("B", "00001", 70.3)):
        config = f"全配重45t·支腿全伸8.45×7.9m·360°·伸缩码{code}·主臂18.3m"
        chart = select_chart(repo.model_capacity(*key), repo.crane_model(*key), config, 18.3, tag=tag, radius=3)
        assert [q for r, b, q in chart["points"] if r == 3 and b == 18.3] == [expected]
        charts.append(chart)
    assert len(appendices(charts)) == 2
    assert performance_citation("X.capacity.csv 第15页（回增系原表真实值，已核对）", "X.pdf") == "《X》第 15 页"


def test_transfer_shared_chart_and_leg_evidence(repo):
    api = LiftApi(repo)
    result = api.calculate(case("rail-transfer-demo"))
    html = api.report(result["report_id"])
    assert html.count('class="matrix"') == 1 and "7.8 A/B" in html
    assert "A 机已确认负荷率超限区段" in html and "B 机已确认负荷率超限区段" in html
    for i in range(2):
        peak = max(s["ratios"][i] for s in result["segments"])
        assert f"{peak:.2%}" in html


def test_transfer_nonmonotone_ties_and_unconfirmed_overload():
    chart = dict(tag="A", brand="甲", model="乙", boom=20, tonnage=25, counterweight=None, family="", notes=[],
                 points=[[5, 20, 10], [6, 20, 6], [7, 20, 6], [8, 20, 7]])
    segments = [dict(leg=2, radii=[(5.1, 7.1)], unsafe=[], unknown=["A 机区间内负荷率可能超限"])]
    trace_transfer(chart, segments, 0)
    assert chart["used"] == [6, 7, 8] and chart["controls"] == [6, 7]
    assert chart["legs"] == [2] and not chart["overloads"]
    assert "待核区段" in str(dual_section([chart], [5]).blocks)


def test_wide_word_and_html_retain_all_columns(repo):
    api = LiftApi(repo)
    data = case()
    data.pop("load")
    data["crane"] = dict(brand="三一", model="STC1200T7")
    token = api.calculate(data)["id"]
    report = api._get_report(token)
    tables = [b for s in report.sections if s.role == "chart" for b in s.blocks if isinstance(b, Table)]
    assert len(tables) == 2
    assert sum(len(t.headers)-1 for t in tables) == 14
    assert sum(mark == "chosen" for t in tables for mark in t.marks.values()) == 1
    assert api.report(token).count('class="chart wide"') == 2
    word = Document(BytesIO(api.render(token, "docx")[0]))
    assert any(s.page_width > s.page_height for s in word.sections)
