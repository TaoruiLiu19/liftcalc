# -*- coding: utf-8 -*-
"""PyInstaller 入口：等价于 python -m liftcalc.dusk。"""
from __future__ import annotations

import os

from liftcalc import dusk


def main() -> None:
    # auto = 原生窗口优先，失败自动回退到 Edge/Chrome 独立窗口
    os.environ.setdefault("LIFTCALC_UI", "auto")
    try:
        dusk.main()
    except SystemExit:
        raise
    except BaseException as error:  # 与 dusk.__main__ 一致：无控制台时也要弹窗
        dusk._report_fatal(error)
        raise


if __name__ == "__main__":
    main()
