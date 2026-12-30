"""回转中心至下车尾端的纵向距离。单机立面图允许按本次工程覆盖。"""

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

PACK = Path(__file__).parent / "pack" / "crane"


@dataclass(frozen=True)
class RearDimension:
    method: str = "missing"
    offset_m: float | None = None
    page: str = ""
    basis: str = ""
    reference: str = ""
    version: str = ""

    @property
    def label(self) -> str:
        if self.method == "hidden":
            return ""
        if self.offset_m is None:
            return "车尾距未核实，图中不标间距"
        if self.method == "manual":
            return f"车尾距 {self.offset_m:.3f} m（手动填写）"
        return f"车尾距 {self.offset_m:.3f} m（{self.version}，PDF 第{self.page}页）"

    def gap_label(self, gap: float) -> str:
        if self.offset_m is None:
            raise ValueError("未核实车尾尺寸，不能标注间距")
        return f"d={gap:.3f} m"


def _dimension(row: dict[str, str], source: str) -> RearDimension:
    page, ref, basis = row["page"], row["reference"], row["basis"]
    if row["method"] == "missing":
        return RearDimension(page=page, basis=basis, reference=ref)
    # 同名车型的不同版本可能更换底盘，换用新版性能表后须重新核对尺寸链。
    chain = row["chain_mm"]
    if not (row["method"] == "chain" and row["config"] and row["version"]
            and ref and ref == source and basis and re.fullmatch(r"[1-9][0-9]*", page)
            and re.fullmatch(r"[1-9][0-9]*(?:\+[1-9][0-9]*)+", chain)):
        return RearDimension(basis="工况、规格书版本或尺寸链未核实")
    mm = sum(int(value) for value in chain.split("+"))
    return RearDimension("chain", mm / 1000, page,
                         f"{basis}，合计 {chain}={mm} mm", ref, row["version"])


@lru_cache(maxsize=1)
def _catalog():
    with (PACK / "models.csv").open(encoding="utf-8-sig", newline="") as f:
        sources = {(r["brand"], r["model"]): r["source_doc"] for r in csv.DictReader(f)}
    result = {}
    with (PACK / "rear_offsets.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row["brand"], row["model"]
            result.setdefault(key, {})[row["config"]] = _dimension(row, sources.get(key, ""))
    return result


def rear_dimension(brand: str, model: str, config: str | None = None, *,
                   offset_m: float | Literal["auto", ""] | None = "auto") -> RearDimension:
    if offset_m != "auto" and (not offset_m or offset_m <= 0):
        return RearDimension(method="hidden")
    records = _catalog().get((brand, model), {})
    # importer 在工况名末尾附加主臂长度，同一底盘的不同臂长共用尺寸。
    name = re.sub(r"·主臂[0-9]+(?:\.[0-9]+)?m$", "", config or "")
    default = records.get(name, records.get("", RearDimension()))
    if offset_m == "auto" or offset_m == default.offset_m:
        return default
    return RearDimension(method="manual", offset_m=offset_m)
