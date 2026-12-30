"""吊物几何与重心：四索夹角/索力、所需起升高度、双机按重心分载。

坐标约定（吊物局部坐标，原点在吊物**形心**）：

* ``x`` 沿吊物长度方向，水平，指向**远离吊车**一侧；
* ``y`` 沿吊物宽度方向，水平，垂直立面（``+y`` 为靠近观察者一侧，记「前」）；
* ``z`` 竖向向上。

吊物按长方体看待：``length`` × ``width`` × ``height``，形心在体心。
重心用相对形心的偏移 ``(cg_x, cg_y, cg_z)`` 描述，这是现场最容易核对的写法
（偏心量直接量自形心）。

四个吊点默认在顶面四角，可用 ``lug_inset`` 向形心内缩。水平吊装时，
吊钩位于吊物重心正上方，吊索从吊钩接到四个固定吊点。

索力模型（静力、线分配，与支腿反力同一套假定）::

    R_i = W/4 · (1 + s_x·2e_x/L_x) · (1 + s_y·2e_y/L_y)
    T_i = R_i / cos θ_i,   tan θ_i = run_i / h_sling

式中 ``L_x = 到位后两吊点的 x 跨距``、``L_y`` 为 y 跨距，``e`` 为重心相对吊点
形心的偏心，``run_i`` 为吊点在水平面上到吊钩投影的距离。偏心时四根索受力不同，
这就是"重心偏心时四根索力不均"的来源。

顶面直吊按上式分配。吊梁的四点可任意布置，按竖向力与两轴力矩
平衡求解非负反力范围，名义反力取可行线段中点。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations

from liftcalc.core.errors import InfeasibleSectionError

# 以最远水平投影估算，使各上索偏离竖直不超过 30°。
DEFAULT_SLING_ANGLE_TO_HORIZONTAL = 60.0
MAX_INCLUDED_ANGLE = 60.0
#: 索与竖直夹角超过此值（即与水平夹角小于 45°）要提示
MAX_SLING_ANGLE_FROM_VERTICAL = 45.0
#: 重心偏心的数值容差（m），小于它按"无偏心"处理
CG_TOL = 1e-6


@dataclass(frozen=True)
class Spreader:
    mass_t: float
    rise_m: float  # 吊物顶面至吊梁等效吊点平面
    points: tuple[tuple[float, float, float], ...]  # 吊耳销孔中心
    envelope_radius_mm: float | None = None


@dataclass(frozen=True)
class LoadShape:
    """吊物长方体 + 重心偏心 + 吊点内缩 + 吊索高度（全部 m）。"""

    length: float = 3.2
    width: float = 3.2
    height: float = 3.8
    cg_x: float = 0.0
    cg_y: float = 0.0
    cg_z: float = 0.0
    lug_inset: float = 0.0
    sling_height: float | None = None
    spreader: Spreader | None = None

    def validate(self) -> None:
        for name, value in (("长", self.length), ("宽", self.width), ("高", self.height)):
            if not math.isfinite(value) or value <= 0:
                raise InfeasibleSectionError(f"吊物{name}度必须为正")
        if not math.isfinite(self.lug_inset) or self.lug_inset < 0:
            raise InfeasibleSectionError("吊点内缩距离不得为负")
        if 2 * self.lug_inset >= min(self.length, self.width):
            raise InfeasibleSectionError("吊点内缩过大，两个吊点已经重合")
        if abs(self.cg_x) > self.length / 2 + CG_TOL:
            raise InfeasibleSectionError("重心超出吊物长度范围，请检查重心坐标")
        if abs(self.cg_y) > self.width / 2 + CG_TOL:
            raise InfeasibleSectionError("重心超出吊物宽度范围，请检查重心坐标")
        if abs(self.cg_z) > self.height / 2 + CG_TOL:
            raise InfeasibleSectionError("重心超出吊物高度范围，请检查重心坐标")
        if self.sling_height is not None and (
            not math.isfinite(self.sling_height) or self.sling_height <= 0
        ):
            raise InfeasibleSectionError("吊物顶面至吊钩中心的竖向距离必须为正")
        if self.spreader:
            beam = self.spreader
            if self.lug_inset or len(beam.points) != 4:
                raise InfeasibleSectionError("吊梁需单独指定四个吊点，不适用吊点内缩")
            if not all(math.isfinite(v) and v > 0 for v in (beam.mass_t, beam.rise_m)):
                raise InfeasibleSectionError("吊梁质量和顶面至吊梁吊点高度须为正")
            if self.sling_height is not None and self.sling_height <= beam.rise_m:
                raise InfeasibleSectionError("吊钩中心须高于吊梁吊点平面")
            radius = beam.envelope_radius_mm
            if radius is not None and (not math.isfinite(radius) or radius <= 0):
                raise InfeasibleSectionError("下索及附件包络半径须为正")
            for i, (x, y, z) in enumerate(beam.points, 1):
                if not all(map(math.isfinite, (x, y, z))) or abs(z) > self.height / 2:
                    raise InfeasibleSectionError(f"吊点 {i} 高度超出吊物范围")
                dx, dy = abs(x) - self.length / 2, abs(y) - self.width / 2
                if dx > 0 and dy > 0:
                    raise InfeasibleSectionError(f"吊点 {i} 须对应吊物的一个侧面或顶面")
                if z < self.height / 2 and max(dx, dy) <= 0:
                    raise InfeasibleSectionError(f"吊点 {i} 的垂直下索穿过或贴靠吊物，请将销孔外伸至轮廓外")
                if z < self.height / 2 and radius and max(dx, dy)*1000 <= radius + 1e-9:
                    raise InfeasibleSectionError(f"吊点 {i} 的下索及附件包络触及吊物，请增大销孔外伸量")

    def min_side_offset_mm(self) -> float | None:
        if not self.spreader:
            return None
        return min((1000 * max(abs(x)-self.length/2, abs(y)-self.width/2)
                    for x,y,z in self.spreader.points if z < self.height/2), default=None)

    # ---- 派生量 -----------------------------------------------------------
    @property
    def lug_x(self) -> float:
        return self.length / 2 - self.lug_inset

    @property
    def lug_y(self) -> float:
        return self.width / 2 - self.lug_inset

    @property
    def cg_from_lug_center(self) -> tuple[float, float]:
        """重心相对四吊点形心的偏心（吊点对称布置时即相对形心）。"""
        return self.cg_x, self.cg_y

    def default_sling_height(self) -> float:
        """按最远上索与水平成 60° 推算顶面至钩心距离。"""
        run = max(math.hypot(p.x - self.cg_x, p.y - self.cg_y) for p in lugs(self))
        return self.beam_rise + run * math.tan(math.radians(DEFAULT_SLING_ANGLE_TO_HORIZONTAL))

    @property
    def beam_rise(self) -> float:
        return self.spreader.rise_m if self.spreader else 0.0


@dataclass(frozen=True)
class Lug:
    """吊物吊点（吊物局部坐标，m）。"""

    index: int
    name: str
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class Sling:
    """一根吊索的几何与受力。"""

    index: int
    name: str
    x: float
    y: float
    run: float            # 吊点到吊钩投影的水平距离
    length: float         # 吊索展开长度（吊钩中心到吊点）
    angle_deg: float      # 与竖直方向的夹角
    share: float          # 竖向分载比例（四根之和为 1）
    force_t: float        # nominal tension in tonne-force
    equilibrium_min_kn: float
    equilibrium_max_kn: float


@dataclass(frozen=True)
class SlingReport:
    slings: tuple[Sling, ...]
    sling_height: float
    derived_height: bool
    max_force_t: float
    min_force_t: float
    max_angle_deg: float
    min_angle_deg: float
    notes: tuple[str, ...]
    included_angle_deg: float
    governing_pair: tuple[int, int]


@dataclass(frozen=True)
class DualSplit:
    """双机抬吊的负荷分配。"""

    left_share: float
    right_share: float
    left_x: float
    right_x: float
    basis: str            # "cg" 按重心 | "ratio" 兜底比例


def lugs(shape: LoadShape) -> tuple[Lug, ...]:
    """自定义吊耳按输入编号，默认按远前、近前、远后、近后排列。"""
    if shape.spreader:
        return tuple(Lug(i, f"P{i}", *p) for i, p in enumerate(shape.spreader.points, 1))
    x, y, z = shape.lug_x, shape.lug_y, shape.height / 2
    return (
        Lug(1, "远前", x, y, z),
        Lug(2, "近前", -x, y, z),
        Lug(3, "远后", x, -y, z),
        Lug(4, "近后", -x, -y, z),
    )


def _reaction_bounds(points: tuple[Lug, ...], x: float, y: float) -> list[tuple[float, float]]:
    """四竖向反力满足三个平衡方程。可行线段的端点至少有一索反力为零。"""
    def cross(a: Lug, b: Lug) -> float:
        return (a.x - x) * (b.y - y) - (a.y - y) * (b.x - x)

    if any(math.hypot(a.x - b.x, a.y - b.y) < CG_TOL for a, b in combinations(points, 2)):
        raise InfeasibleSectionError("吊梁吊点水平投影重合")
    solutions = []
    for a, b, c in combinations(points, 3):
        areas = (cross(b, c), cross(c, a), cross(a, b))
        total = sum(areas)
        if abs(total) < 1e-12:
            continue
        shares = [0.0] * 4
        for point, area in zip((a, b, c), areas):
            shares[point.index - 1] = area / total
        if min(shares) >= -1e-10:
            solutions.append(shares)
    bounds = [(max(0.0, min(s)), max(s)) for s in zip(*solutions)]
    if not bounds or any(high <= 1e-10 for _, high in bounds):
        raise InfeasibleSectionError("重心水平投影须严格位于四吊点围成的区域内，吊点不得全部共线")
    return bounds


def vertical_reaction_bounds(shape: LoadShape) -> list[tuple[float, float]]:
    """四根竖直下索在吊物一端的静力可行分担比例，不假定索具刚度。"""
    shape.validate()
    return _reaction_bounds(lugs(shape), shape.cg_x, shape.cg_y)


def _included_angle(points: tuple[Lug, ...], shape: LoadShape, height: float):
    """在钩心比较全部六对上索的三维单位向量。"""
    def unit(p: Lug):
        v = (p.x - shape.cg_x, p.y - shape.cg_y, -height)
        length = math.hypot(*v)
        return tuple(t / length for t in v)

    def angle(a: Lug, b: Lug):
        chord = math.dist(unit(a), unit(b))
        return math.degrees(2 * math.asin(min(1.0, chord / 2)))

    return max((angle(a, b), (a.index, b.index)) for a, b in combinations(points, 2))


def sling_report(shape: LoadShape, weight_t: float) -> SlingReport:
    """四索几何与索力。weight_t 是吊件重量（t），不含吊钩与索具。"""
    shape.validate()
    if not math.isfinite(weight_t) or weight_t <= 0:
        raise InfeasibleSectionError("吊物质量必须为正")

    derived = shape.sling_height is None
    rise = shape.default_sling_height() if derived else float(shape.sling_height or 0.0)
    height = rise - shape.beam_rise
    if height <= 0:
        raise InfeasibleSectionError("吊物顶面至吊钩中心的竖向距离必须为正")

    span_x = 2 * shape.lug_x
    span_y = 2 * shape.lug_y
    fx = 2 * shape.cg_x / span_x
    fy = 2 * shape.cg_y / span_y
    if not shape.spreader and (abs(fx) >= 1 or abs(fy) >= 1):
        raise InfeasibleSectionError(
            "重心水平投影超出四个吊点围成的范围，无法维持所设水平吊装姿态"
        )

    items: list[Sling] = []
    points = lugs(shape)
    bounds = _reaction_bounds(points, shape.cg_x, shape.cg_y) if shape.spreader else []
    upper_weight = weight_t + (shape.spreader.mass_t if shape.spreader else 0.0)
    included, pair = _included_angle(points, shape, height)
    for lug in points:
        if bounds:
            lower, upper = bounds[lug.index - 1]
            fraction = (lower + upper) / 2
        else:
            side_x = (1 + (fx if lug.x > 0 else -fx)) / 2
            side_y = (1 + (fy if lug.y > 0 else -fy)) / 2
            fraction = side_x * side_y
            lower = max(0.0, side_x + side_y - 1)
            upper = min(side_x, side_y)
        run = math.hypot(lug.x - shape.cg_x, lug.y - shape.cg_y)
        angle = math.degrees(math.atan2(run, height))
        full_tension = upper_weight * math.hypot(run, height) / height
        items.append(
            Sling(
                index=lug.index,
                name=lug.name,
                x=lug.x,
                y=lug.y,
                run=run,
                length=math.hypot(run, height),
                angle_deg=angle,
                share=fraction,
                force_t=fraction * full_tension,
                equilibrium_min_kn=lower * full_tension * 9.80665,
                equilibrium_max_kn=upper * full_tension * 9.80665,
            )
        )

    forces = [item.force_t for item in items]
    angles = [item.angle_deg for item in items]
    notes: list[str] = []
    if derived:
        notes.append(
            f"按水平距离最远的上索与水平面成 60° 估算，吊物顶面至钩心 {rise:.2f} m"
        )
    if max(angles) > MAX_SLING_ANGLE_FROM_VERTICAL + 1e-9:
        notes.append(
            f"吊索与竖直方向夹角最大 {max(angles):.1f}°，超过 {MAX_SLING_ANGLE_FROM_VERTICAL:.0f}°，"
            "建议加长吊索或改用横梁"
        )
    if shape.spreader:
        notes.append("吊梁按刚性梁系、梁重心与吊物重心竖向对齐计算。另核梁体、吊耳、索具承载及实际净空。")
        if shape.min_side_offset_mm() is not None and shape.spreader.envelope_radius_mm is None:
            notes.append("侧吊仅核对下索中心线，未输入下索及附件最大包络半径，实际净距待核。")
    elif max(forces) - min(forces) > 1e-6:
        notes.append(
            f"四根吊索的名义拉力因重心偏移而不同，最大 {max(forces)*9.80665:.2f} kN、最小 {min(forces)*9.80665:.2f} kN"
            f"（相差 {max(forces) / max(min(forces), 1e-9):.2f} 倍）"
        )
    if abs(shape.cg_x) > CG_TOL or abs(shape.cg_y) > CG_TOL:
        notes.append(
            "按吊物水平、吊钩位于重心正上方计算各索长度和夹角；四索分担采用静力分配假定。"
        )

    return SlingReport(
        slings=tuple(items),
        sling_height=rise,
        included_angle_deg=included,
        governing_pair=pair,
        derived_height=derived,
        max_force_t=max(forces),
        min_force_t=min(forces),
        max_angle_deg=max(angles),
        min_angle_deg=min(angles),
        notes=tuple(notes),
    )


def required_lift_height(shape: LoadShape, clearance: float) -> float:
    """所需起升高度 = 吊物底净空 + 吊物高度 + 吊索竖直高度（吊钩中心离地）。"""
    if not math.isfinite(clearance) or clearance < 0:
        raise InfeasibleSectionError("吊物底面离地高度不得为负")
    report = sling_report(shape, weight_t=1.0)
    return clearance + shape.height + report.sling_height


def dual_split(
    shape: LoadShape,
    *,
    left_x: float | None = None,
    right_x: float | None = None,
) -> DualSplit:
    """双机抬吊：按重心在两吊点之间的位置分配负荷。

    左吊点在 ``left_x``、右吊点在 ``right_x``（吊物局部坐标，m），默认取两端吊点。
    重心越靠近哪台，哪台分到的荷载越大。
    """
    shape.validate()
    left = -shape.lug_x if left_x is None else float(left_x)
    right = shape.lug_x if right_x is None else float(right_x)
    if not right > left:
        raise InfeasibleSectionError("双机吊点位置需满足右吊点在左吊点右侧")
    if not left <= shape.cg_x <= right:
        raise InfeasibleSectionError(
            "重心落在两台吊车的吊点之外，吊物会倾覆；请调整吊点或重心"
        )
    left_share = (right - shape.cg_x) / (right - left)
    return DualSplit(
        left_share=left_share,
        right_share=1.0 - left_share,
        left_x=left,
        right_x=right,
        basis="cg",
    )


def fallback_split(ratio: float = 0.6) -> DualSplit:
    """没有重心信息时的兜底分配（默认 60/40）。"""
    if not 0 < ratio < 1:
        raise InfeasibleSectionError("分配比例需在 (0, 1) 内")
    return DualSplit(
        left_share=ratio,
        right_share=1.0 - ratio,
        left_x=0.0,
        right_x=0.0,
        basis="ratio",
    )
