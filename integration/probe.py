"""Probe a staged release with the target Python, never with the checkout on sys.path."""
import base64
import json
import math
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory


def verify_release(root):
    manifest = json.loads((root/"manifest.json").read_text("utf8"))
    if sys.version_info < (3,12):
        raise RuntimeError("需要 Python 3.12 或更新版本")
    for lib,limits in manifest["dependencies"].items():
        installed = tuple(map(int,version(lib).split(".")[:2]))
        low,high = limits
        if installed < tuple(low) or (high and installed >= tuple(high)):
            raise RuntimeError(f"{lib} {version(lib)} 不在支持的版本范围内")
    sys.path.insert(0,str(root/"engine"))
    from liftcalc.api.worker import dispatch
    from liftcalc.api.contracts import Project
    from liftcalc.data.repo import Repo
    repo = Repo(root/"data/published.sqlite")
    if dispatch({"action":"version"},repo) != manifest["versions"]:
        raise ValueError("计算内核与清单版本不一致")
    if not dispatch({"action":"models"},repo)["models"]:
        raise ValueError("机型库为空")
    if Project.model_json_schema() != json.loads((root/"contracts/project.schema.json").read_text("utf8")):
        raise ValueError("工程协议与模块不一致")
    with TemporaryDirectory() as folder:
        for name,fixture in json.load(sys.stdin).items():
            case = fixture["case"]
            r = dispatch({"action":"calculate","case":case},repo,folder)
            if "cap" in r:
                values = dict(status=r["cap"]["status"],required=r["cap"]["required"],drawing=bool(r["svg"]),
                              angle=r["load"]["included_angle_deg"],scale=r["scale"])
            else:
                values = dict(status=r["status"],loads=r["loads"],shares=r["shares"],
                              clearance=r["clearance"]["lower_m"],poses=len(r["poses"]),
                              drawings=[d["kind"] for d in r["drawings"]],
                              booms=[c["boom"] for c in r["configurations"]],
                              flags=sorted({s for row in r["segments"] for s in row["unsafe"]+row["unknown"]}),
                              lower=[p.get("force_kn",p.get("max_kn")) for p in r.get("beam",{}).get("lower",[])])
            if not equal(values,fixture["expected"]):
                raise ValueError(f"{name} 结果偏离基准 {values}")
            if name == "rail-transfer-beam":
                for fmt,sig in (("html",b"<html"),("docx",b"PK"),("svg",b"<svg"),("dxf",b"SECTION"),("png",b"PNG")):
                    index = None if fmt in ("html","docx") else 0
                    data = dispatch(dict(action="export",case=case,format=fmt,index=index),repo,folder)
                    if sig not in base64.b64decode(data["content"]):
                        raise ValueError(f"模块导出失败 {fmt}")
            print(f"OK {name}",flush=True)


def equal(actual,expected):
    if isinstance(expected,float):
        return math.isclose(actual,expected,abs_tol=1e-7,rel_tol=0)
    if isinstance(expected,list):
        return len(actual)==len(expected) and all(equal(a,e) for a,e in zip(actual,expected))
    if isinstance(expected,dict):
        return actual.keys()==expected.keys() and all(equal(actual[k],v) for k,v in expected.items())
    return actual==expected


if __name__=="__main__":
    verify_release(Path(sys.argv[1]))
