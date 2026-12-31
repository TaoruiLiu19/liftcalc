import base64
import json
from pathlib import Path

import pytest

from liftcalc.api import LiftApi
from liftcalc.api.worker import dispatch
from liftcalc.data.importer import build_db
from liftcalc.data.repo import Repo

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo(tmp_path):
    db = tmp_path/"catalog.sqlite"
    build_db(ROOT/"src/liftcalc/data/pack", db, "api-test")
    return Repo(db)


@pytest.mark.parametrize("name", ["single-spreader", "rail-transfer-independent"])
def test_worker_exports_without_replanning(repo, tmp_path, monkeypatch, name):
    case = json.loads((ROOT/f"cases/{name}.json").read_text("utf8"))
    api = LiftApi(repo)
    assert api.validate_case(case)["valid"]
    assert api.get_version()["data"] == "api-test"
    r = dispatch(dict(action="calculate", case=case), repo, tmp_path)
    assert len(list(tmp_path.glob("*.json.gz"))) == 1
    monkeypatch.setattr(LiftApi, "calculate", lambda *_: pytest.fail("unexpected recalculation"))
    def export(fmt, index=None):
        req = dict(action="export", case=case, format=fmt, index=index)
        return base64.b64decode(dispatch(req, repo, tmp_path)["content"])
    assert export("svg",0).decode() == (r["svg"] if "id" in r else r["drawings"][0]["svg"])
    assert b"SECTION" in export("dxf",0)
    assert export("png",0).startswith(b"\x89PNG")
    assert export("docx").startswith(b"PK")
    html = export("html").decode()
    assert "<html" in html and 'class="matrix"' in html and 'class="chosen"' in html
    with pytest.raises(ValueError):
        export("svg",-1)
