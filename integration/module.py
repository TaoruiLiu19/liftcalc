"""Build and atomically promote locally built LiftCalc modules, without patching a host."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"src/liftcalc"
OUT = ROOT/"release"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/"src"))

from integration.active import resolve
from tools.check_embedded import smoke


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def json_file(p):
    return json.loads(p.read_text("utf8"))


def write_json(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf8",newline="\n")


def files(root):
    return {f.relative_to(root).as_posix():sha(f) for f in sorted(root.rglob("*"))
            if f.is_file() and f!=root/"manifest.json"}


def dependencies():
    from packaging.requirements import Requirement
    cfg = tomllib.loads((ROOT/"pyproject.toml").read_text("utf8"))["project"]
    deps = {}
    for raw in cfg["dependencies"]+cfg["optional-dependencies"]["desktop"]:
        req = Requirement(raw)
        if req.name in {"typer","bottle","pywebview"}:
            continue
        spec = {s.operator:[int(n) for n in s.version.split(".")] for s in req.specifier}
        if set(spec)-{">=","<"}:
            raise ValueError(f"更新模块版本检查以支持 {raw}")
        deps[req.name] = [spec[">="],spec.get("<")]
    return deps


def ui(standalone=False):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("请安装 Node.js 并按 frontend/pnpm-lock.yaml 准备前端依赖")
    commands = [["node_modules/vue-tsc/bin/vue-tsc.js","--noEmit"]]
    if standalone:
        commands.append(["node_modules/vite/bin/vite.js","build"])
    else:
        commands.append(["build-embedded.mjs"])
    for args in commands:
        subprocess.run([node,*args],cwd=ROOT/"frontend",check=True)


def bundle(stage):
    from liftcalc.api import LiftApi
    from liftcalc.core.version import catalog_version
    from liftcalc.data.importer import build_db
    from liftcalc.data.repo import Repo

    pkg = stage/"engine/liftcalc"
    tracked = subprocess.check_output(["git","ls-files","-z","src/liftcalc"],cwd=ROOT).decode().split("\0")
    for name in filter(None,tracked):
        src = ROOT/name
        path = src.relative_to(SOURCE)
        if path.parts[0] in ("dusk_static","cli","dusk.py"):
            continue
        if src.suffix not in (".py",".sql",".yaml",".csv",".png"):
            continue
        dest = pkg/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,dest)
    db = stage/"data/published.sqlite"
    build_db(pkg/"data/pack",db,catalog_version(pkg/"data/pack"))
    versions = LiftApi(Repo(db)).get_version()
    (stage/"ui").mkdir()
    shutil.copyfile(ROOT/"out/embedded/hoist-panel.js",stage/"ui/hoist-panel.js")
    shutil.copytree(ROOT/"contracts",stage/"contracts")
    shutil.copyfile(ROOT/"CHANGELOG.md",stage/"CHANGELOG.md")
    shutil.copyfile(ROOT/"integration/active.py",stage/"worker.py")
    shutil.copyfile(ROOT/"integration/README.md",stage/"README.md")
    for name in ("host.ts", "types.ts"):
        shutil.copyfile(ROOT/"frontend/src"/name,stage/"contracts"/name)
    write_json(stage/"regression.json", reference_cases())
    deps = dependencies()
    def requirement(name, bounds):
        lo,hi = bounds
        return name+">="+".".join(map(str,lo))+(",<"+".".join(map(str,hi)) if hi else "")
    (stage/"requirements.txt").write_text("".join(requirement(k,v)+"\n" for k,v in deps.items()),"utf8")
    commit = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    dirty = bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT))
    manifest = dict(module="liftcalc",versions=versions,revision=commit,dirty=dirty,python=">=3.12",
                    dependencies=deps,files=files(stage))
    write_json(stage/"manifest.json",manifest)
    return manifest


def verify_files(stage):
    manifest = json_file(stage/"manifest.json")
    if manifest.get("module")!="liftcalc" or manifest["versions"]["api"]!=1 or manifest["versions"]["project"]!=1:
        raise ValueError("模块或接口版本不兼容")
    if files(stage)!=manifest["files"]:
        raise ValueError("模块文件校验失败")
    return sha(stage/"manifest.json")


def reference_cases():
    return {name:dict(case=json_file(ROOT/f"cases/{name}.json"),expected=expected)
            for name,expected in json_file(ROOT/"tests/reference_results.json").items()}


def verify(stage, python):
    key = verify_files(stage)
    fixtures = json_file(stage/"regression.json")
    if set(fixtures) != set(reference_cases()):
        raise ValueError("模块基准算例不完整")
    subprocess.run([python,"-I","-B","-X","utf8",str(ROOT/"integration/probe.py"),str(stage)],
                   input=json.dumps(fixtures).encode(),check=True,timeout=240,cwd=stage)
    smoke(stage/"ui/hoist-panel.js", cases=[f["case"] for f in fixtures.values()])
    if verify_files(stage) != key:
        raise ValueError('验证期间模块发生变化')
    return key


def build():
    ui()
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        stage = Path(temp)/"bundle"
        stage.mkdir()
        m = bundle(stage)
        key = verify(stage,sys.executable)
        name = f"liftcalc-module-{m['versions']['engine']}-{m['revision'][:8]}-{key[:10]}.zip"
        with zipfile.ZipFile(Path(temp)/name,"w",zipfile.ZIP_DEFLATED) as archive:
            for path in [*m["files"],"manifest.json"]:
                archive.write(stage/path,path)
        archive_path = OUT/name
        os.replace(Path(temp)/name,archive_path)
        print(archive_path)
        return archive_path


def unpack(archive,stage):
    # No extractall: reject traversal, Windows device names, ADS and case aliases.
    seen = set()
    with zipfile.ZipFile(archive) as z:
        if sum(item.file_size for item in z.infolist()) > 128*1024*1024:
            raise ValueError("超出模块包大小限制")
        for item in z.infolist():
            name = item.orig_filename
            parts = name.split("/")
            if (name != item.filename or ":" in name or "\\" in name or name.casefold() in seen or
                    any(p in ("",".","..") or p.endswith((" ",".")) or PureWindowsPath(p).is_reserved()
                        for p in parts)):
                raise ValueError("非法的模块路径")
            seen.add(name.casefold())
            dest = stage/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(item) as src,dest.open("xb") as out:
                shutil.copyfileobj(src,out)


@contextmanager
def exclusive(store):
    lock = store/".sync-lock"
    lock.mkdir()
    try:
        yield
    finally:
        lock.rmdir()


def switch(target,archive=None,*,python=None):
    target = target.resolve(strict=True)
    runtime = target/"runtime/venv/Scripts/python.exe"
    if not python:
        python = runtime if runtime.exists() else sys.executable
    store = target/"modules/liftcalc"
    if not store.resolve().is_relative_to(target):
        raise ValueError("模块目录超出目标工程")
    versions = store/"versions"
    versions.mkdir(parents=True,exist_ok=True)
    if versions.resolve()!=versions:
        raise ValueError("模块版本目录不能指向其他路径")
    pointer = store/"active.json"
    with exclusive(store), tempfile.TemporaryDirectory(dir=store) as tmp:
        active = resolve(target).name if pointer.exists() else None
        if archive is None:
            release = resolve(target,previous=True)
            if verify_files(release)!=release.name:
                raise ValueError("回退版本标识错误")
            key = verify(release,python)
        else:
            stage = Path(tmp)/"module"
            stage.mkdir()
            unpack(archive,stage)
            key = verify(stage,python)
            release = versions/key
            if release.resolve()!=release:
                raise ValueError('非法的版本目录')
            if release.exists():
                if verify_files(release)!=key:
                    raise ValueError("已有版本损坏")
            else:
                stage.rename(release)
        if key!=active:
            new = Path(tmp)/"next.json"
            write_json(new,dict(active=key,previous=active))
            os.replace(new,pointer)
        print("Active:",release)
        return release


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["build","sync","rollback","test","publish","verify","run","desktop"])
    parser.add_argument("--target",type=Path,default=os.environ.get("LIFTCALC_TARGET"))
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--python",help="Target Python interpreter")
    args=parser.parse_args()
    if args.action in ("sync","rollback") and not args.target:
        parser.error("请指定 --target 或 LIFTCALC_TARGET，目标应为已存在的宿主根目录")
    if args.archive and args.action not in ("sync","verify"):
        parser.error("--archive 仅适用于 sync 和 verify")
    if args.action in ("test","publish"):
        subprocess.run([sys.executable,"-m","pytest","-q","-o","addopts="],cwd=ROOT,check=True)
        ui(standalone=True)
    if args.action in ("run","desktop"):
        ui(standalone=True)
        if args.action=="run":
            subprocess.run([sys.executable,"-m","liftcalc.dusk"],env={**os.environ,"PYTHONPATH":str(ROOT/"src")},cwd=ROOT,check=True)
        else:
            subprocess.run([str(ROOT/"packaging/build_portable.bat")],cwd=ROOT,check=True)
        return
    if args.action=="rollback":
        switch(args.target,python=args.python)
        return
    if args.action=="verify":
        if not args.archive:
            parser.error("需要 --archive")
        with tempfile.TemporaryDirectory() as tmp:
            unpack(args.archive,Path(tmp))
            verify(Path(tmp),args.python or sys.executable)
        return
    archive=args.archive or build()
    if args.action=="sync" or (args.action=="publish" and args.target):
        switch(args.target,archive,python=args.python)


if __name__=="__main__":
    main()
