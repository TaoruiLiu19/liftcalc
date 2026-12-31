"""Resolve a single pinned release for the embedded UI and its one-shot Python worker."""
import json
import re
import sys
from pathlib import Path


def resolve(target: Path, previous=False) -> Path:
    store = target / "modules/liftcalc"
    state = json.loads((store/"active.json").read_text("utf8"))
    key = state["previous" if previous else "active"]
    if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key):
        raise ValueError("没有可用的模块版本")
    release = store/"versions"/key
    if release.resolve() != target.resolve()/"modules/liftcalc/versions"/key or not release.is_dir():
        raise ValueError("模块路径无效")
    return release


if __name__=="__main__":
    sys.dont_write_bytecode = True
    release = Path(__file__).resolve().parent if sys.argv[1] == "--local" else resolve(Path(sys.argv[1]))
    if "--panel" in sys.argv:
        print(release/"ui/hoist-panel.js")
    else:
        sys.path.insert(0,str(release/"engine"))
        from liftcalc.api.worker import dispatch
        from liftcalc.data.repo import Repo
        repo = Repo(release/"data/published.sqlite")
        cache = Path(sys.argv[2])/release.name if len(sys.argv)>2 else None
        print(json.dumps(dispatch(json.load(sys.stdin),repo,cache),ensure_ascii=False,allow_nan=False))
