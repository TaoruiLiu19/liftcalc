"""Per-piece rigging snapshots. The editable catalogue never changes a saved case."""
import json
import os
import tempfile
from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from liftcalc.core.errors import InputError

_lock = Lock()


class Gear(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=64)
    mass_kg: float = Field(ge=0)
    swl_t: float = Field(gt=0)


class CatalogueEntry(Gear):
    id: str = Field(min_length=1, max_length=80)


class BeamLayout(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    kind: Literal["frame", "large", "small"]
    count: Literal[1, 2] = 1
    direction: Literal["x", "y"] = "x"
    connection: Literal["surface", "basket"] = "surface"
    length_m: float = Field(gt=0)
    width_m: float = Field(gt=0)
    height_m: float = Field(gt=0)
    lower_span_m: float = Field(gt=0)
    spacing_m: float = Field(ge=0, default=0)
    upper_spacing_m: float | None = Field(default=None,gt=0)
    auto_spacing: bool = False


def catalogue(path: Path, entries=None):
    with _lock:
        if entries is None:
            if not path.exists():
                return []
            entries_in = json.loads(path.read_text(encoding="utf8"))
        else:
            entries_in = entries
        records = TypeAdapter(list[CatalogueEntry]).validate_python(entries_in)
        if len({r.id for r in records}) != len(records) or len({r.name for r in records}) != len(records):
            raise InputError("索具库中存在重复名称或编号")
        result = [r.model_dump() for r in records]
        if entries is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as tmp:
                json.dump(result, tmp, ensure_ascii=False, indent=2)
            try:
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        return result


def check_gear(load, selections):
    """Compare individual static envelopes to user-specified SWL in this hitch."""
    beam = load.get("spreader")
    slots = {("U" if beam else "S")+str(s["index"]): (s["length"],s.get("equilibrium_max_kn"))
             for s in load["slings"]}
    if beam:
        slots.update({f"T{s['index']}": (s["length"], s["max_kn"]) for s in beam["lower"]})
        for i, band in enumerate(beam.get("bands", []), 1):
            slots[f"B{i}"] = (band["length"], None)
    if selections.keys()-slots.keys():
        raise InputError("所选索具编号与吊挂布置不匹配，请重新选择")
    rows, issues = [], []
    for key, (length, force) in slots.items():
        if key not in selections:
            continue
        gear = selections[key]
        demand = force / 9.80665 if force is not None else None
        exceeded = demand is not None and demand > gear.swl_t+1e-9
        if exceeded:
            issues.append(f"{key}（{gear.name}）静拉力上限 {demand:.3f} tf 超过 SWL {gear.swl_t:g} t")
        rows.append(dict(slot=key, length=length, **gear.model_dump(), demand_t=demand,
                         status="超限" if exceeded else "待核" if demand is None else "静力未超限"))
    pending = []
    missing = [key for key in slots if key not in selections]
    unknown = [key for key in selections if not key.startswith("B") and slots[key][1] is None]
    if missing:
        pending.append("未选规格 " + "、".join(missing) + "。")
    if unknown:
        pending.append("当前布置未平衡，无法核对 " + "、".join(unknown) + " 的静拉力。")
    if beam and beam.get("bands"):
        pending.append("托底带 B1、B2 的带内张力与承载能力待核。")
    return dict(rows=rows, mass_t=sum(g.mass_kg for g in selections.values())/1000,
                issues=issues, pending=bool(pending), pending_reason="".join(pending))


def transfer_gear_check(case, beam, shares):
    """Static comparison at each individual leg, independent of route choice."""
    demands = {}
    for i, slots in enumerate(case.upper_slots):
        load = (beam["bars"][i]["upper_kn"]/9.80665 if case.independent
                else case.suspended_mass*shares[i])
        for slot in slots:
            demands[slot] = load
    if beam:
        for i, leg in enumerate(beam["lower"], 1):
            # Independent beams already include the drop assembly at its upper end.
            demands[f"T{i}"] = (leg["top_kn"]/9.80665 if case.independent
                                else leg["max_kn"]/9.80665 + leg["rigging"])
    rows = []
    for slot, demand in demands.items():
        item = case.gear.get(slot)
        values = item.model_dump() if item else dict(name="未选规格", mass_kg=None, swl_t=None)
        status = "待核" if not item else "超限" if demand > item.swl_t + 1e-9 else "静力未超限"
        rows.append(dict(slot=slot, **values, demand_t=demand, status=status))
    return dict(rows=rows, mass_kg=sum(g.mass_kg for g in case.gear.values()))
