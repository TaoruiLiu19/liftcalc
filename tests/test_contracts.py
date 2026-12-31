import json
from pathlib import Path

import pytest
from liftcalc.api.contracts import Project, calculation_input, migrate_case
from liftcalc.core.version import catalog_version
from liftcalc.dusk import DesktopApi
from liftcalc.data.repo import Repo

ROOT = Path(__file__).resolve().parents[1]


def test_current_contract():
    assert Project.model_json_schema() == json.loads((ROOT/"contracts/project.schema.json").read_text("utf8"))
    assert catalog_version(ROOT/"src/liftcalc/data/pack").startswith("catalog-")


@pytest.mark.parametrize("name", ["single","single-spreader","rail-transfer-independent","rail-transfer-demo","rail-transfer-beam"])
def test_preserve_native_inputs(name):
    raw = json.loads((ROOT/f"cases/{name}.json").read_text("utf8"))
    project = migrate_case(raw)
    assert migrate_case(project) == project
    assert calculation_input(project) == raw
    assert DesktopApi.validate_case(project)["valid"]


def test_blank_legacy_and_future_projects():
    old = {"format":"cosco-hoist-1","editor":{"mode":"dual","dual":{"mass":None}}}
    project = migrate_case(old)
    assert project["editor"]["dual"] == {"mass":None,"mode":"direct"}
    assert "mode" not in old["editor"]["dual"]
    with pytest.raises(ValueError,match="草稿"):
        calculation_input(project)
    with pytest.raises(ValueError,match="版本"):
        migrate_case(dict(project,version=100))


def test_report_identifies_build():
    api = DesktopApi(Repo(ROOT/"data/liftcalc.sqlite"))
    r = api.calculate(migrate_case(json.loads((ROOT/"cases/single.json").read_text("utf8"))))
    html = api.report(r["id"])
    for value in (r["versions"]["engine"],r["versions"]["data"],r["input_digest"][:16]):
        assert value and value in html
