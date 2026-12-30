"""Compare semantic results only. Never regenerate expectations during a test."""
import json
from pathlib import Path

from liftcalc.data.importer import build_db
from liftcalc.data.repo import Repo
from liftcalc.dusk import DesktopApi

ROOT = Path(__file__).resolve().parents[1]
CASES = ["single", "single-spreader", "rail-transfer-demo", "rail-transfer-independent", "rail-transfer-beam"]


def summarize(r):
    if "cap" in r:
        c = r["cap"]
        return dict(status=c["status"], required=c["required"], drawing=bool(r["svg"]),
                    angle=r["load"]["included_angle_deg"], scale=r["scale"])
    return dict(status=r["status"], loads=r["loads"], shares=r["shares"],
                clearance=r["clearance"]["lower_m"], poses=len(r["poses"]),
                drawings=[d["kind"] for d in r["drawings"]],
                booms=[c["boom"] for c in r["configurations"]],
                flags=sorted({issue for s in r["segments"] for issue in s["unsafe"]+s["unknown"]}),
                lower=[p.get("force_kn",p.get("max_kn")) for p in r.get("beam",{}).get("lower",[])])


def measure(db):
    build_db(ROOT/"src/liftcalc/data/pack", db, "baseline")
    api = DesktopApi(Repo(db))
    return {name:summarize(api.calculate(json.loads((ROOT/f"cases/{name}.json").read_text("utf8"))))
            for name in CASES}


def test_published_baseline(tmp_path):
    import pytest
    expected = json.loads((ROOT/"tests/reference_results.json").read_text("utf8"))
    for name, values in measure(tmp_path/"baseline.sqlite").items():
        for key,value in values.items():
            target = expected[name][key]
            if isinstance(target,float) or (isinstance(target,list) and target and isinstance(target[0],float)):
                assert value == pytest.approx(target, abs=1e-7), (name,key)
            else:
                assert value == target, (name,key)
