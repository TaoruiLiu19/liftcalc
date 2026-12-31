"""Optional project-supplied checks. Never infer reactions or capacities from the artwork."""
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from liftcalc.core.errors import InputError

Positive = Annotated[float, Field(gt=0)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Supports(Input):
    span_x: Positive
    span_y: Positive
    pad_x: Positive
    pad_y: Positive
    area: Positive
    allowable: Positive
    reactions: list[Annotated[float,Field(ge=0)]] = Field(min_length=4,max_length=4)

    @model_validator(mode="after")
    def dimensions(self):
        if self.area > self.pad_x*self.pad_y+1e-9 or self.pad_x>self.span_x or self.pad_y>self.span_y:
            raise ValueError("请复核垫板尺寸、有效面积及支腿跨距")
        if not any(self.reactions):
            raise ValueError("请提供该工况的支腿反力")
        return self


class Review(Input):
    supports: Supports | None = None

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_review(cls, data):
        # Older projects can include retired single-crane review fields.
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k not in {"survey", "gear", "upper"}}
        return data


def evaluate(case):
    s = case.review.supports
    if not s:
        return []
    if case.mode != "single" or not case.load:
        raise InputError("支腿复核须提供单机吊物参数")
    rows, issues = [], []
    for i, reaction in enumerate(s.reactions, 1):
        q = reaction / s.area
        if q > s.allowable:
            issues.append(f"R{i} 平均压力 {q:.2f} kPa 超过 {s.allowable:g} kPa")
        rows.append([f"R{i}", f"{reaction:g}", f"{s.area:g}", f"{q:.2f}", f"{s.allowable:g}",
                     f"{q/s.allowable:.1%}", "超限" if q > s.allowable else "未超限"])
    return [dict(
        code=4, title="支腿布置与地基平均压力", rows=rows, issues=issues,
        headers=["支腿","反力 / kN","有效面积 / m²","平均压力 / kPa","允许值 / kPa","利用率","比较"],
        notes=[
            "支腿反力和有效承压面积按本工况输入。平均压力等于各支腿反力除以有效面积。",
            f"垫板 {s.pad_x:g} × {s.pad_y:g} m。支腿中心纵距 {s.span_x:g} m，横距 {s.span_y:g} m。",
            "未核算偏压、垫板强度、沉降及地下设施。反力来源及地基条件须另行确认。",
        ],
    )]
