# -*- coding: utf-8 -*-
"""一键重建 liftcalc 免安装文件夹。

由 build_portable.bat 调用；也可手工运行：
    E:\\python\\Python312\\python.exe packaging\\build.py

改动程序后，只需重新双击 build_portable.bat。
"""
from __future__ import annotations

import contextlib
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src"
PKG = SRC / "liftcalc"
VENV_SITE = ROOT / ".venv" / "Lib" / "site-packages"
CASES = ROOT / "cases"

EXE_NAME = "启动吊装工作台"
OUT = ROOT.parent / "liftcalc-免安装版"
BUILD = HERE / "_build"
DIST = BUILD / "dist"
WORK = BUILD / "work"
STAGE = DIST / EXE_NAME

HIDDEN_IMPORTS = [
    # 项目入口
    "liftcalc.dusk", "liftcalc.cli.main",
    # 计算与出图依赖
    "numpy", "pydantic", "pydantic_core", "pint", "yaml", "docx", "ezdxf",
    "typer", "bottle", "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont",
    # 原生窗口（pywebview + pythonnet）；失败时 dusk.py 自动回退浏览器独立窗口
    "clr", "clr_loader", "clr_loader.netfx", "pythonnet",
    "webview", "webview.platforms.edgechromium",
    "webview.platforms.winforms", "webview.platforms.win32",
]

EXCLUDES = [
    "pytest", "_pytest", "hypothesis", "sympy", "docxtpl",
    "tkinter", "PyQt5", "PySide6", "matplotlib", "pandas", "scipy",
    "IPython", "notebook",
]


def fail(message: str) -> None:
    print(f"[失败] {message}", file=sys.stderr)
    raise SystemExit(1)


def check_inputs() -> None:
    if importlib.util.find_spec("PyInstaller") is None:
        fail("当前 Python 没有 PyInstaller。请用基础 Python 运行 build_portable.bat，"
             "或设置 LIFTCALC_BASE_PY 指向已安装 PyInstaller 的 Python。")
    for path in (SRC, VENV_SITE, CASES, PKG / "data" / "pack", PKG / "dusk_static"):
        if not path.exists():
            fail(f"缺少输入：{path}")
    if not (PKG / "data" / "schema.sql").is_file():
        fail(f"缺少表结构：{PKG / 'data' / 'schema.sql'}")


def add_data(source: Path, target: str) -> list[str]:
    return ["--add-data", f"{source}{os.pathsep}{target}"]


def run_pyinstaller() -> None:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    DIST.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    os.environ["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SRC), str(VENV_SITE), os.environ.get("PYTHONPATH", "")) if part
    )

    args = [
        sys.executable, "-m", "PyInstaller",
        "--onedir", "--clean", "--noconfirm",
        "--name", EXE_NAME,
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(HERE),
        "--paths", str(SRC),
        "--paths", str(VENV_SITE),
        "--additional-hooks-dir", str(VENV_SITE / "webview" / "__pyinstaller"),
        *sum((["--hidden-import", item] for item in HIDDEN_IMPORTS), []),
        *sum((["--exclude-module", item] for item in EXCLUDES), []),
        "--collect-data", "webview",
        "--collect-data", "pythonnet",
        "--collect-data", "pint",
        "--collect-data", "ezdxf",
        "--collect-data", "docx",
        "--collect-binaries", "clr_loader",
        *add_data(PKG / "drawing" / "assets", "liftcalc/drawing/assets"),
        *add_data(PKG / "dusk_static", "liftcalc/dusk_static"),
        *add_data(PKG / "data" / "pack", "liftcalc/data/pack"),
        *add_data(PKG / "data" / "schema.sql", "liftcalc/data"),
        str(HERE / "entry.py"),
    ]
    print(f"[打包] {sys.executable} -m PyInstaller ...（首次约需 1~3 分钟）", flush=True)
    subprocess.run(args, check=True, cwd=str(ROOT))


def assemble() -> None:
    exe = STAGE / f"{EXE_NAME}.exe"
    if not exe.is_file():
        fail(f"PyInstaller 未生成 {exe}")

    OUT.mkdir(parents=True, exist_ok=True)
    # 只清理上次由本脚本生成的项目，不动目录里用户自己放的文件
    for name in (f"{EXE_NAME}.exe", "_internal", "cases", "使用说明.txt",
                 "liftcalc-url.txt", "selfcheck.log"):
        target = OUT / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    # 自检/异常退出可能留下临时数据库目录
    for item in OUT.glob("liftcalc-*"):
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)

    for item in STAGE.iterdir():
        if item.is_dir():
            shutil.copytree(item, OUT / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, OUT / item.name)
    shutil.copytree(CASES, OUT / "cases", dirs_exist_ok=True)
    shutil.copy2(HERE / "使用说明.txt", OUT / "使用说明.txt")

    required = [
        OUT / f"{EXE_NAME}.exe",
        OUT / "_internal" / "liftcalc" / "dusk_static" / "index.html",
        OUT / "_internal" / "liftcalc" / "data" / "pack" / "formulas.yaml",
        OUT / "_internal" / "liftcalc" / "data" / "schema.sql",
        OUT / "cases" / "README.md",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        fail("打包产物缺少：\n  " + "\n  ".join(missing))

    # 中间产物不再占用磁盘；下次重建会重新生成
    with contextlib.suppress(OSError):
        shutil.rmtree(BUILD)

    size = sum(path.stat().st_size for path in OUT.rglob("*") if path.is_file())
    print(f"[完成] {OUT}  ({size / 1024 / 1024:.0f} MB)")
    print(f"[完成] 双击 {OUT / (EXE_NAME + '.exe')} 即可启动。")


if __name__ == "__main__":
    check_inputs()
    run_pyinstaller()
    assemble()
