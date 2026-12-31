"""A3 vector sheets for a horizontal two-hook rail transfer."""
import math
from itertools import accumulate

from liftcalc.crane.transfer import world
from liftcalc.data.rear import rear_dimension
from liftcalc.drawing import dim
from liftcalc.drawing.annotation import clear_annotation_lines, nearby_labels, place_label
from liftcalc.drawing.body import BODY_MODEL_FRONT, MODEL_REAR, draw_truck, drawing_axles
from liftcalc.drawing.figures import (
    BOOM_HEAD_REACH, HINGE_H, LIFT_SHEAVE_RADIUS, ElevationModel, _Paper,
    _draw_boom, _draw_hook_block, _draw_luffing_cylinder, _draw_rope,
)
from liftcalc.drawing.primitives import ALIGN_CENTER, ALIGN_RIGHT, Circle, Figure, Line, Polyline, Text
from liftcalc.drawing.sheet import Sheet, draw_frame, draw_ground, title_block
from liftcalc.drawing.style import (
    LAYER_RIGGING, LAYER_THIN, LAYER_TRACE_A, LAYER_TRACE_B, LAYER_TRACE_CENTER, LAYER_TRACE_GATE,
    SCALE_LADDER,
)


def drawing(title, number, max_scale, kind, *, meta=None, total=4, schematic=False):
    page = Sheet(420, 297)
    denominator = next((n for n in SCALE_LADDER if 1000/n <= max_scale),
                       max(500, math.ceil(1000/max_scale/50)*50))
    fig = Figure(title, page.width, page.height)
    fig.meta["kind"] = kind
    fig.meta["scale"] = 1000 / denominator
    draw_frame(fig, page)
    title_block(fig, page, title=title, subtitle="A3", scale_text="示意" if schematic else f"1:{denominator}",
                drawing_no=f"DT-0{number}", project=(meta.project if meta else "") or "列车双机抬吊上轨",
                designer=meta.author if meta else "", date="", sheet_no=f"{number}/{total}")
    return fig, 1000/denominator


def cross(fig, x, y, r):
    fig.add(Line(x-r,y,x+r,y,"CENTER"), Line(x,y-r,x,y+r,"CENTER"))


def beam_outline(fig, limits, y, depth):
    left, right = min(limits), max(limits)
    fig.add(Polyline(((left,y-depth),(right,y-depth),(right,y+depth),(left,y+depth)),
                     True, LAYER_TRACE_CENTER))
    if depth > 1.5:
        for z in (y-depth+.8,y+depth-.8):
            fig.add(Line(left,z,right,z,LAYER_TRACE_CENTER))


def statics(case, result, corners, *, meta=None):
    """First-angle projections of the same horizontal suspended load."""
    a, b = case.hooks
    top_z = case.bottom + case.height
    beam = case.beam
    beam_z = top_z + (beam.rise if beam else 0)
    hook_z = [beam_z + case.upper_rise(i) for i in range(2)]
    extent = [max(size, *(2*abs(p[i]) for p in case.beam_corners)) if beam else size
              for i,size in enumerate((case.length,case.width))]
    fig, k = drawing("双机抬吊静力图", 1,
                     min(262/sum(extent), 145/(max(hook_z)+extent[1])), "statics", meta=meta,
                     total=5 if beam else 4)
    length, width = k*case.length, k*case.width
    gap = 49
    left = 221 - (sum(extent)*k + gap)/2 + (extent[0]*k-length)/2
    right = left + length
    end_left = right + gap + (sum(extent)*k-length-width)/2
    end_right = end_left + width
    x_front, x_end = (left+right)/2, (end_left+end_right)/2
    plan_bottom = 65 + (extent[1]*k-width)/2
    plan_top = plan_bottom + width
    y_plan = (plan_bottom+plan_top)/2
    ground = plan_top + 45 + (extent[1]*k-width)/2
    y0, y1 = ground+k*case.bottom, ground+k*top_z
    hook_y = [ground+k*z for z in hook_z]
    view_title_y = max(hook_y) + 17
    fig.add(Text(36,281,"吊物水平悬吊 · 第一角画法 · 竖向布置示意",height=4.5))

    # Left view sits to the right of the front view in first-angle projection.
    # The two mitre points carry the plan width to the horizontal end-view axis.
    for x in (left, right):
        dim.dashed(fig,(x,y0-2),(x,plan_top+2),layer=LAYER_THIN)
    for y in (y0, y1):
        dim.dashed(fig,(right+2,y),(end_left-2,y),layer=LAYER_THIN)
    for x,y in ((end_left,plan_top),(end_right,plan_bottom)):
        dim.dashed(fig,(right+2,y),(x,y),layer=LAYER_THIN)
        dim.dashed(fig,(x,y),(x,y0-2),layer=LAYER_THIN)
    dim.dashed(fig,(end_left,plan_top),(end_right,plan_bottom),layer=LAYER_THIN)

    def vertical_view(lo, hi, x_point, title):
        fig.add(Polyline(((lo,y0),(hi,y0),(hi,y1),(lo,y1))),
                Line(lo-7,ground,hi+7,ground,LAYER_THIN),
                Text((lo+hi)/2,view_title_y,title,height=4,align=ALIGN_CENTER))
        positions = [x_point(lug) for lug in case.hooks]
        join = ground+k*beam_z
        if beam:
            for _,box in case.beam_bodies:
                beam_outline(fig, [x_point(p) for p in box.corners], join, min(1.8,k*beam.rise/4))
            for pos,z in sorted({(x_point(p),p[2]) for p in beam.points}):
                pin_y=y0+k*(case.height/2+z)
                fig.add(Line(pos,pin_y,pos,join,LAYER_RIGGING),Circle(pos,pin_y,.9,LAYER_RIGGING,filled=True))
        same_position = abs(positions[0]-positions[1]) < 1e-6
        same_hook = same_position and abs(hook_y[0]-hook_y[1]) < 1e-6
        if same_hook:
            fig.add(Text(positions[0]+4,hook_y[0]+5,"A、B 吊钩（投影重合）",height=3))
        for i,(x,y) in enumerate(zip(positions,hook_y)):
            for u in set(map(x_point,case.upper_eyes(i))):
                fig.add(Line(u,join,x,y,LAYER_RIGGING), Circle(u,join,.92,LAYER_RIGGING))
                if len(case.upper_eyes(i))>1 and (dist:=math.hypot(x-u,y-join))>3:
                    dim.arrow(fig,u+.45*(x-u),join+.45*(y-join),(x-u)/dist,(y-join)/dist,layer=LAYER_RIGGING)
            if same_hook and i == 1:
                break
            fig.add(Circle(x,y,1.5))
            if len(case.upper_eyes(i)) == 1:
                dim.arrow(fig,x,join+min(6,(y-join)*.75),0,1,layer=LAYER_RIGGING)
            if not same_hook:
                side = -1 if x < positions[1-i] or (same_position and i == 0) else 1
                align = ALIGN_RIGHT if side < 0 else "left"
                dim.leader(fig,(x,y),(x+side*5,y+5),f"{'AB'[i]} 吊钩",align=align,height=3,dot=False)
        gx, gy = x_point(case.cg), y0+k*(case.cg[2]+case.height/2)
        fg = max(3.5, min(9, (y1-y0)*.35))
        fig.add(Circle(gx,gy,1.4),Line(gx,gy,gx,gy-fg,LAYER_RIGGING),
                Text(gx+2,gy-fg+2.5,"W",height=3.2))
        dim.arrow(fig,gx,gy-fg,0,-1,layer=LAYER_RIGGING)

    vertical_view(left,right,lambda p: x_front+k*p[0],"主视图")
    vertical_view(end_left,end_right,lambda p: x_end-k*p[1],"左视图 · 吊物端面")
    dim.v_dim(fig,y0,y1,left-12,f"H={case.height:.2f} m",ref_x=left)
    dim.v_dim(fig,y0,y1,end_right+12,f"H={case.height:.2f} m",ref_x=end_right,side="right")
    dim.h_dim(fig,end_left,end_right,ground-13,f"B={case.width:.2f} m",
              ref_y=y0,above=False)

    def plan(p):
        return x_front+k*p[0], y_plan+k*p[1]

    fig.add(Polyline(tuple(map(plan,corners))),
            Text(x_front,ground-33,"俯视图",height=4,align=ALIGN_CENTER))
    if beam:
        for _,box in case.beam_bodies:
            fig.add(Polyline(tuple(map(plan,box.corners)),True,LAYER_TRACE_CENTER))
        note = "两根独立吊梁" if case.independent else "平衡梁"
        fig.add(Text(36,268,f"青色为{note}，红点为吊物吊点，UA、UB 为吊钩投影。",height=3.3,layer=LAYER_TRACE_CENTER))
        for tag, hook in zip("AB",case.hooks):
            for eye in case.upper_eyes("AB".index(tag)):
                fig.add(Circle(*plan(eye),.72,LAYER_RIGGING))
            x,y=plan(hook)
            fig.add(Circle(x,y,1.2,LAYER_TRACE_CENTER))
            dim.leader(fig,(x,y),(x+5,y+4),"U"+tag,height=3,dot=False)
    pins = beam.points if beam else (a,b)
    pts = [plan(p) for p in (*pins,case.cg)]
    if not beam:
        fig.add(Line(*pts[0],*pts[1],"CENTER"))
    for i,(px,py) in enumerate(pts):
        if beam and i < 4:
            fig.add(Circle(px,py,.9,LAYER_RIGGING,filled=True))
        else:
            fig.add(Circle(px,py,1.4))
            cross(fig,px,py,2.4)
    dim.h_dim(fig,left,right,57,f"L  {case.length:.2f} m",ref_y=plan_bottom)
    dim.v_dim(fig,plan_bottom,plan_top,left-12,f"B={case.width:.2f} m",ref_x=left)

    if beam:
        desc = "    ".join(f"{t} 梁 P{v.pins[0]}、P{v.pins[1]}" for t,v in zip("AB",beam.bars)) if case.independent else f"平衡梁 {beam.length:g} × {beam.width:g} m"
        fig.add(Text(36,48,f"吊钩水平间距 {math.dist(a,b):.2f} m    ·    {desc}    ·    下索 4 根（投影可能重合）",height=3.2))
    else:
        for i, (label, value) in enumerate((("AG",math.dist(a,case.cg[:2])),
                                           ("BG",math.dist(b,case.cg[:2])),("AB",math.dist(a,b)))):
            fig.add(Text(36+i*66,48,f"{label}  {value:.2f} m",height=3.3))
    fig.add(Text(36,38,f"A 吊钩中心离地高度 {hook_z[0]:.2f} m",height=3.2),
            Text(114,38,f"B 吊钩中心离地高度 {hook_z[1]:.2f} m",height=3.2),
            Text(192,38,f"吊物底面离地  {case.bottom:.2f} m",height=3.2))
    labels = ("上吊点 UA","上吊点 UB","吊物重力 W") if beam else ("A 吊索拉力 FA","B 吊索拉力 FB","吊物重力 W")
    if case.independent:
        labels = ("A 钩静反力","B 钩静反力","吊物重力 W")
    masses = [case.suspended_mass*f for f in result["shares"]]+[case.mass]
    for i,(label,mass) in enumerate(zip(labels,masses)):
        fig.add(Text(36+i*72,27,f"{label}  {mass*9.80665:.2f} kN",height=3.3))
    for name,(px,py) in zip(("P1","P2","P3","P4","G") if beam else "ABG",pts):
        if case.independent and name.startswith("P"):
            label = Text(px+3.6,py+(7 if py>=y_plan else 6),name,height=3.2,layer=LAYER_RIGGING)
        else:
            label = Text(px+2,py+5,name,height=3.2)
        fig.add(place_label(fig,nearby_labels(label),bounds=(34,62,406,ground-7)) or label)
    clear_annotation_lines(fig)
    return fig


def first_gate_crossing(case):
    """First side change across the finite segment joining the slew centres."""
    a,b = (crane.center for crane in case.cranes)
    length = math.dist(a,b)
    if length < 1e-9:
        return None
    tx,ty = (b[0]-a[0])/length, (b[1]-a[1])/length
    nx,ny = ty,-tx
    route = case.route
    previous_side = 0
    for i,(p,q) in enumerate(zip(route,route[1:])):
        d = (p[0]-a[0])*nx+(p[1]-a[1])*ny
        e = (q[0]-a[0])*nx+(q[1]-a[1])*ny
        if abs(d) > 1e-9:
            previous_side = 1 if d > 0 else -1
        if previous_side*e >= -1e-9:
            continue
        u = max(0.0,min(1.0,d/(d-e)))
        pose = case.pose((i+u)/(len(route)-1))
        along = (pose[0]-a[0])*tx+(pose[1]-a[1])*ty
        if 0 < along < length:
            def inclination(x,y):
                return math.degrees(math.atan2(abs(x*tx+y*ty),abs(x*nx+y*ny)))
            return pose, inclination(pose[2],pose[3]), inclination(q[0]-p[0],q[1]-p[1])
    return None


def patterned_path(fig, points, dash, gap, layer):
    """Carry the dash phase through vertices of a sampled path."""
    distance = 0.0
    period = dash + gap
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        if length < 1e-9:
            continue
        end = distance + length
        dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        for mark in range(math.floor(distance / period), math.ceil(end / period)):
            lo = max(distance, mark * period) - distance
            hi = min(end, mark * period + dash) - distance
            if hi > lo:
                fig.add(Line(a[0] + lo*dx, a[1] + lo*dy, a[0] + hi*dx, a[1] + hi*dy, layer))
        distance = end


def trajectory(case, result, corners, *, meta=None):
    poses = [case.pose(s["start"]) for s in result["segments"]]+[case.pose(1)]
    disks = case.obstacles
    beam_corners = case.beam_corners
    bounds = [world(p,c) for p in poses for c in (*corners,*beam_corners)]
    bounds.extend(p for crane in case.cranes for p in crane.box.corners)
    for x,y,r in disks:
        bounds.extend(((x-r,y-r),(x+r,y+r)))
    rail_extent = case.length*.67
    rails = [(world(poses[-1],(-rail_extent,y)),world(poses[-1],(rail_extent,y)))
             for y in (-case.gauge/2,case.gauge/2)]
    bounds.extend(p for line in rails for p in line)
    xs,ys = zip(*bounds)
    fig,k = drawing("双机转运轨迹平面图", 2,
                    min(313/(max(xs)-min(xs)), 178/(max(ys)-min(ys))), "trajectory", meta=meta,
                    total=5 if case.beam else 4)
    mx,my = (min(xs)+max(xs))/2,(min(ys)+max(ys))/2
    def paper(p):
        return 219+(p[0]-mx)*k,159+(p[1]-my)*k

    for left,right in rails:
        fig.add(Line(*paper(left),*paper(right),"NOTE"))
    # Sleepers identify the target track; their spacing is a drawing convention.
    for j in range(19):
        u=rail_extent*(j/9-1)
        ends=[paper(world(poses[-1],(u,side*case.gauge*.76))) for side in (-1,1)]
        fig.add(Line(*ends[0],*ends[1],"THIN"))
    ca,cb = case.cranes
    crossing = first_gate_crossing(case)
    gate_pose = crossing[0] if crossing else None
    if crossing:
        dim.dash_dot(fig, paper(ca.center), paper(cb.center), layer="NOTE")
        fig.add(Polyline(tuple(paper(world(gate_pose,p)) for p in corners),True,LAYER_TRACE_GATE),
                Text(36,269,f"首次通过两机之间 · 吊物纵轴 {crossing[1]:.1f}°，形心移动方向 {crossing[2]:.1f}°",
                     height=3.5,layer=LAYER_TRACE_GATE),
                Text(36,261,"均为与两机回转中心连线法线的夹角",height=3.0,layer=LAYER_TRACE_GATE))

    layers = (LAYER_TRACE_A, LAYER_TRACE_B)
    patterns = ((4.5, 2.0), (1.6, 2.1))
    for crane, layer in zip(case.cranes, layers):
        px,py = paper(crane.center)
        fig.add(Polyline(tuple(paper(p) for p in crane.box.corners), True, layer),
                Circle(px, py, 1.8, layer), Line(px-3, py, px+3, py, layer),
                Line(px, py-3, px, py+3, layer))
    for x,y,r in disks:
        px,py = paper((x,y))
        fig.add(Circle(px, py, r*k, "NOTE"))

    legs = len(case.route)-1
    start_outline = tuple(paper(world(poses[0], p)) for p in corners)
    end_outline = tuple(paper(world(poses[-1], p)) for p in corners)
    patterned_path(fig, (*start_outline, start_outline[0]), 4, 2, "OUTLINE")
    fig.add(Polyline(end_outline, True, "OUTLINE"))
    if case.beam:
        for pose in (poses[0],gate_pose,poses[-1]):
            if pose:
                for _,box in case.beam_bodies:
                    fig.add(Polyline(tuple(paper(world(pose,p)) for p in box.corners),True,LAYER_TRACE_CENTER))
                for hook,layer in zip(case.hooks,layers):
                    fig.add(Circle(*paper(world(pose,hook)),1.2,layer,filled=True))
        fig.add(Text(403,260,"青色为两根独立吊梁包络" if case.independent else "青色矩形为平衡梁包络",height=3.2,align=ALIGN_RIGHT,layer=LAYER_TRACE_CENTER))
    for lug, (dash, gap), layer in zip(case.hooks, patterns, layers):
        path = tuple(paper(world(p,lug)) for p in poses)
        patterned_path(fig, path, dash, gap, layer)

    centerline = tuple(paper(p[:2]) for p in case.route)
    fig.add(Polyline(centerline, False, LAYER_TRACE_CENTER))
    distances = list(accumulate((math.dist(a, b) for a, b in zip(centerline, centerline[1:])), initial=0.0))
    travel = distances[-1]
    if travel >= 10:
        for fraction in ((.25, .5, .75) if travel >= 60 else (.5,)):
            position = fraction * travel
            for a, b, lo, hi in zip(centerline, centerline[1:], distances, distances[1:]):
                if lo <= position < hi:
                    dx, dy = (b[0]-a[0])/(hi-lo), (b[1]-a[1])/(hi-lo)
                    dim.arrow(fig, a[0]+dx*(position-lo), a[1]+dy*(position-lo), dx, dy,
                              size=3.8, layer=LAYER_TRACE_CENTER)
                    break
    start, end = centerline[0], centerline[-1]
    fig.add(Circle(*start, 2.0, LAYER_TRACE_CENTER), Circle(*end, 2.0, LAYER_TRACE_CENTER))
    label = trajectory_labels(fig)
    label(start, "P0 起吊", LAYER_TRACE_CENTER, below=True, height=4.5)
    label(end, f"P{legs} 落位", LAYER_TRACE_CENTER, height=4.5)
    for tag, crane, layer in zip("AB", case.cranes, layers):
        px, py = paper(crane.center)
        label((px, py), f"{tag} 机", layer, height=4.6)
    if gate_pose:
        label(paper(gate_pose[:2]), "通过两机间隙时的姿态", LAYER_TRACE_GATE, height=3.5)
    for index, (x,y,_) in enumerate(disks, 1):
        label(paper((x, y)), f"障碍物 {index}", "NOTE", height=3.1)
    marked = [start, end]
    for index in sorted({round(legs*fraction) for fraction in (.25, .5, .75)} - {0, legs}):
        point = centerline[index]
        if all(math.dist(point, previous) >= 24 for previous in marked):
            fig.add(Circle(*point, 1.1, LAYER_TRACE_CENTER))
            label(point, f"P{index}", LAYER_TRACE_CENTER, below=True, height=3.3)
            marked.append(point)

    spacing = math.dist(ca.center,cb.center)
    fig.add(Text(36,282,f"P0 起吊  →  P{legs} 落位",height=5),
            Text(403,281,f"回转中心距 {spacing:.2f} m   ·   两机占地净距 {ca.box.distance(cb.box):.2f} m",
                 height=3.6,align=ALIGN_RIGHT),
            Text(403,269,f"全程水平净距下界 {math.floor(result['clearance']['lower_m']*1000)/1000:.3f} m",
                 height=3.6,align=ALIGN_RIGHT),
            Text(36,14,f"吊物长 {case.length:g} m   ·   吊物宽 {case.width:g} m   ·   轨距 {case.gauge:g} m",
                 height=3.4),
            Line(36,40,56,40,LAYER_TRACE_CENTER),Text(62,42,"吊物形心轨迹",height=3.8),
            Text(154,42,"矩形：起重机占地包络 · 十字：回转中心",height=3.6),
            Text(154,30,"吊物：起吊虚线 / 落位实线",height=3.6),
            Text(154,18,"圆形：障碍物禁入区",height=3.5))
    for y, tag, (dash, gap), layer in zip((29, 19), "AB", patterns, layers):
        patterned_path(fig, ((36, y), (56, y)), dash, gap, layer)
        fig.add(Text(62, y+2, f"吊钩 U{tag} 轨迹" if case.independent else f"上吊点 U{tag} 轨迹" if case.beam else f"吊点 {tag} 轨迹", height=3.6, layer=layer))
    clear_annotation_lines(fig)
    return fig


def trajectory_labels(fig):
    """Place captions near their leader points without covering route strokes."""
    def label(point, content, layer, *, below=False, height=3.8):
        x, y = point
        vertical = -1 if below else 1
        offsets = ((9, vertical*12), (-9, vertical*12), (9, -vertical*12), (-9, -vertical*12),
                   (16, vertical*21), (-16, vertical*21), (19, -vertical*25), (-19, -vertical*25),
                   (28, vertical*33), (-28, vertical*33), (28, -vertical*33), (-28, -vertical*33))
        candidates = (Text(x+dx,y+dy,content,height=height,layer=layer,
                           align=ALIGN_RIGHT if dx < 0 else "left") for dx,dy in offsets)
        note = place_label(fig,candidates,bounds=(35,58,406,260))
        if note:
            left,_,right,_ = note.bbox()
            end_x = right+2 if note.align == ALIGN_RIGHT else left-2
            fig.add(Line(x,y,end_x,note.y-height/2,"NOTE"), note)

    return label


def draw_end_view_profile(fig, paper, profile, center, factor):
    def project(x, z):
        # The temporary drawing uses _Paper's reversed horizontal axis.
        return paper(center-x*factor, z)

    for item in profile.primitives:
        if isinstance(item, Line):
            fig.add(Line(*project(item.x1, item.y1), *project(item.x2, item.y2), item.layer))
        elif isinstance(item, Polyline):
            fig.add(Polyline(tuple(project(x, z) for x, z in item.points), item.closed, item.layer))
        elif isinstance(item, Circle):
            if abs(factor) == 1:
                fig.add(Circle(*project(item.cx,item.cy),item.r*paper.s,item.layer))
            else:
                angles = (i*math.tau/24 for i in range(24))
                points = tuple(project(item.cx+item.r*math.cos(a), item.cy+item.r*math.sin(a)) for a in angles)
                fig.add(Polyline(points, True, item.layer))


def crane_elevation(case, result, side, *, meta=None):
    """Show one crane in the transverse elevation of the initial lift."""
    tag = "AB"[side]
    crane, lug = case.cranes[side], case.hooks[side]
    pose = case.pose(0)
    px, py, cosine, sine = pose

    def transverse(point):
        return -(point[0]-px)*sine + (point[1]-py)*cosine

    center = transverse(crane.center)
    span = [transverse(point) for point in crane.box.corners]
    radius = math.dist(crane.center, world(pose, lug))
    body_top = case.bottom + case.height
    join_z = body_top + (case.beam.rise if case.beam else 0)
    height = join_z + case.upper_rise(side)
    radial = max(-1.0,min(1.0,(lug[1]-center)/radius)) if radius > 1e-9 else 0
    facing = 1 if center <= lug[1] else -1
    reach = (radius - BOOM_HEAD_REACH) / crane.boom
    model = (ElevationModel(crane.boom, math.degrees(math.acos(reach)), radius, height, case.width, case.height)
             if abs(reach) <= 1 else None)

    half_width = case.width/2
    dimension = rear_dimension(crane.brand, crane.model, crane.config)
    rear = dimension.offset_m or MODEL_REAR
    body_ends = (center - facing*(BODY_MODEL_FRONT+MODEL_REAR-rear), center + facing*rear)
    beam_span = [p[1] for p in (case.beam_bodies[side][1].corners if case.independent else case.beam_corners)]
    edge_left = min(-half_width, *span, *body_ends, *beam_span)
    edge_right = max(half_width, *span, *body_ends, *beam_span)
    top = max(height + 2, model.tip_height + .9 if model else HINGE_H + .8)
    fig,k = drawing(f"{tag} 机起吊端视图", 3+side, min(310/(edge_right-edge_left), 178/top),
                    f"elevation-{tag.lower()}", meta=meta,total=5 if case.beam else 4)
    ground = 80
    paper = _Paper(k, 222+k*(edge_left+edge_right)/2, ground)
    draw_ground(fig, 39, 401, ground)

    cargo = ((-half_width,case.bottom), (half_width,case.bottom), (half_width,body_top), (-half_width,body_top))
    fig.add(Polyline(tuple(paper(*point) for point in cargo), True))
    cx, cy = paper(0, body_top)
    # Place the caption outside a narrow end face at small drawing scales.
    if case.width*k >= 12 and case.height*k >= 6:
        _, middle = paper(0, case.bottom+case.height/2)
        fig.add(Text(cx,middle+1.5,"吊物端面",height=2.9,align=ALIGN_CENTER))
    else:
        dim.leader(fig,(cx,cy-2),(cx+14,cy-2),"吊物端面",height=2.8,dot=False)
    x1, bottom = paper(-half_width,case.bottom)
    x2, _ = paper(half_width,case.bottom)
    height_x = min(x1,x2)-7
    dim.h_dim(fig,x1,x2,ground-8,"",ref_y=bottom)
    dim.v_dim(fig,bottom,cy,height_x,"",ref_x=min(x1,x2),side="left")
    fig.add(Text(cx,ground-4,f"短边 {case.width:.2f} m",height=2.9,align=ALIGN_CENTER,layer="DIM"),
            Text(height_x-4,(bottom+cy)/2,f"吊物高度 {case.height:.2f} m",height=2.8,
                 align=ALIGN_CENTER,angle=90,layer="DIM"))

    layer = (LAYER_TRACE_A, LAYER_TRACE_B)[side]
    sx, _ = paper(center, 0)
    # 端视图量取短边方向投影，不能用斜向工作幅度代替横向距离。
    gap_text = ""
    if dimension.offset_m is not None:
        gap = abs(center) - half_width - dimension.offset_m
        if gap > 0:
            tail_x = paper(center + facing * rear, 0)[0]
            edge_x = paper(-facing * half_width, 0)[0]
            dim.h_dim(fig, tail_x, edge_x, ground-24, dimension.gap_label(gap), ref_y=ground)
            gap_text = "d 为车尾至吊物近边的端视投影间距。"
        else:
            gap_text = "车尾与吊物端视投影重叠 " + dimension.gap_label(gap) + "。"
    hx, hy = paper(lug[1], height)
    lift_point = paper(lug[1], join_z)
    if case.beam:
        beam_outline(fig,[paper(y,join_z)[0] for y in beam_span],lift_point[1],min(1.7,k*case.beam.rise/4))
        pins = ([case.beam.points[n-1] for n in case.beam.bars[side].pins]
                if case.independent else case.beam.points)
        for y,z in sorted({(p[1],p[2]) for p in pins}):
            pt=paper(y,case.bottom+case.height/2+z)
            fig.add(Line(*pt,pt[0],lift_point[1],LAYER_RIGGING),Circle(*pt,.85,LAYER_RIGGING,filled=True))
    pivot = paper(center, HINGE_H)
    foot_x1, foot_x2 = paper(max(span),0)[0], paper(min(span),0)[0]
    foot_row = ground-18
    fig.add(Line(foot_x1,foot_row,foot_x2,foot_row,layer),
            Line(foot_x1,foot_row-1.6,foot_x1,foot_row+1.6,layer),
            Line(foot_x2,foot_row-1.6,foot_x2,foot_row+1.6,layer),
            Line(sx,foot_row-1.6,sx,foot_row+1.6,layer),
            Text(foot_x2+3,foot_row+1.5,f"{tag} 机占地包络投影",height=3.0,layer=layer))
    truck = Figure("", 0, 0)
    upper = Figure("", 0, 0)
    local = _Paper(1, 0, 0)
    axles = drawing_axles({}, {"model": crane.model}, crane.brand)
    draw_truck(truck, local, axles, (0, HINGE_H), crane.model, upper_figure=upper, rear_offset=rear)
    draw_end_view_profile(fig,paper,truck,center,facing)
    usable_rope = model is not None and model.block_top < model.tip_height - .61
    if model:
        _draw_boom(upper, local, model)
        _draw_luffing_cylinder(upper, local, model, annotate=False)
        if usable_rope:
            _draw_hook_block(upper, local, model)
            _draw_rope(upper, local, model, annotate=False)
    draw_end_view_profile(fig,paper,upper,center,radial if model else facing)
    fig.add(Circle(*pivot,1.2))
    eyes = [paper(p[1],join_z) for p in case.upper_eyes(side)]
    for eye in eyes:
        fig.add(Line(*eye,hx,hy,LAYER_RIGGING), Circle(*eye,.85,LAYER_RIGGING))
    if not usable_rope:
        fig.add(Circle(hx,hy,1.2))
    label_sign = -1 if sx >= hx else 1
    align = ALIGN_RIGHT if label_sign < 0 else "left"
    if usable_rope:
        rope_x = model.radius + LIFT_SHEAVE_RADIUS
        rope_y = (model.tip_height + model.block_sheave[1])/2
        rx, ry = paper(center + radial*rope_x,rope_y)
        dim.leader(fig,(rx,ry),(rx+label_sign*12,ry+8),"起升钢丝绳",align=align,height=2.9,dot=False)
    dim.leader(fig,(hx,hy),(hx+label_sign*13,hy+6),f"{tag} 吊钩中心  H={height:.2f} m",align=align,height=3.0,dot=False)
    _, ty = lift_point
    label = f"平衡梁上吊点 U{tag}" if case.beam else f"吊点 {tag}"
    if case.independent:
        a,b = case.beam.bars[side].pins
        label = f"{tag} 吊梁 P{a}、P{b}  吊钩投影 U{tag}"
    if case.beam:
        edge = min(x1,x2) if label_sign < 0 else max(x1,x2)
        anchor = max(eyes,key=lambda p:p[0]*label_sign)
        dim.leader(fig,anchor,(edge+label_sign*11,ty+4),f"{tag} 吊梁" if len(eyes)>1 else f"U{tag}",align=align,height=2.8,dot=False)
    else:
        dim.leader(fig,lift_point,(max(x1,x2)+7,ty+2),label,height=2.8,dot=False)
    sling_y = (ty+hy)/2
    sling_align = "left" if label_sign < 0 else ALIGN_RIGHT
    sling_x = (hx+min(eyes,key=lambda p:p[0]*label_sign)[0])/2
    sling_label = f"双肢上索 {case.beam.bars[side].included_deg:g}°" if len(eyes)>1 else "吊索"
    dim.leader(fig,(sling_x,sling_y),(sling_x-label_sign*8,max(sling_y+3,ty+9)),sling_label,align=sling_align,height=2.8,dot=False)

    share_label = "分担静载（含梁及下索具）" if case.beam else "分担的吊物质量"
    fig.add(Text(36,282,f"{tag} 机  ·  {crane.brand} {crane.model}   ·   {crane.config}",height=4.7),
            Text(36,272,"吊物端视（短边 × 高）· P0 起吊 · 竖向布置示意",height=3.6),
            Text(36,46,f"起吊工作幅度 R={radius:.2f} m   ·   固定起重臂长度 {crane.boom:g} m",height=3.5),
            Text(36,37,f"{tag} 机{share_label} {case.suspended_mass*result['shares'][side]:.2f} t   ·   本机计算总起重量 "
                 f"{result['loads'][side]:.2f} t",height=3.5),
            Text(36,28,f"{label}  局部 X={lug[0]:.2f} m，Y={lug[1]:.2f} m",height=3.3),
            Text(36,19,f"{gap_text}{dimension.label}。",height=3.0),
            Text(36,12,"上车及起升钢丝绳按吊物端面投影，底盘采用侧视示意。" +
                 ("" if usable_rope else "臂端与钩位条件不足，省略起升钢丝绳。"),height=2.8))
    clear_annotation_lines(fig)
    return fig


def beam_forces(case, result, *, meta=None):
    """平衡梁两点悬吊，四根下索直接落在用户给定的销孔中心。"""
    beam, state = case.beam, result["beam"]
    name = "双机独立吊梁" if case.independent else "双机共用平衡梁"
    fig,_ = drawing(name+"受力图",5,1,"beam",meta=meta,total=5,schematic=True)
    fig.add(Text(36,281,name+("   /   每机一梁，四根垂直下索" if case.independent else "   /   两上四下"),height=5.6),
            Text(36,268,"轴测示意    ·    上方箭头为两机竖向静力反力    ·    红点为货物吊点",height=3.4,layer="NOTE"))
    hz = case.height/2
    bz = hz + beam.rise
    corners = [(i*case.length/2,j*case.width/2) for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    # 斜向观察梁框，使长侧面与端面的下索同时可见。
    a = math.radians(32)
    c,s = math.cos(a),math.sin(a)
    def project(x,y,z):
        return c*x-s*y, .44*(s*x+c*y)+math.sqrt(1-.44**2)*z

    bounds = [project(*p,z) for p in corners for z in (-hz,hz)]
    bounds.extend(project(*p,bz) for p in case.beam_corners)
    if case.independent:
        bounds.extend(project(*p,bz+case.upper_rise(i)) for i,p in enumerate(case.hooks))
    xs,ys=zip(*bounds)
    k=min(197/(max(xs)-min(xs)),130/(max(ys)-min(ys)))
    def pt(x,y,z):
        u,v=project(x,y,z)
        return 142+k*(u-(min(xs)+max(xs))/2),139+k*(v-(min(ys)+max(ys))/2)

    top,base = [tuple(pt(*p,z) for p in corners) for z in (hz,-hz)]
    fig.add(Polyline(top,True,LAYER_THIN))
    for i in range(4):
        if i==2:
            dim.dashed(fig,base[i],top[i],layer=LAYER_THIN)
        else:
            fig.add(Line(*base[i],*top[i]))
        if i in (1,2):
            dim.dashed(fig,base[i],base[(i+1)%4],layer=LAYER_THIN)
        else:
            fig.add(Line(*base[i],*base[(i+1)%4]))
    # 包络按输入比例投影，梁高、连接上下吊点的纵横构件仅作示意。
    depth = min(2.2,k*beam.rise*.35)
    def member(p,q):
        x,y=pt(*p,bz)
        u,v=pt(*q,bz)
        fig.add(Line(x,y,u,v,LAYER_TRACE_CENTER),
                Line(x,y-depth,u,v-depth,LAYER_TRACE_CENTER),
                Line(x,y,x,y-depth,LAYER_TRACE_CENTER),
                Line(u,v,u,v-depth,LAYER_TRACE_CENTER))

    if case.independent:
        for i,(_,box) in enumerate(case.beam_bodies):
            for a,b in zip(box.corners,box.corners[1:]+box.corners[:1]):
                member(a,b)
            col=(LAYER_TRACE_A,LAYER_TRACE_B)[i]
            for eye in case.upper_eyes(i):
                x,y=pt(*eye,bz)
                fig.add(Polyline(((x-1.5,y),(x-.9,y+2),(x+.9,y+2),(x+1.5,y)),True,col))
    else:
        outline=case.beam_corners
        for p,q in zip(outline,outline[1:]+outline[:1]):
            member(p,q)
        cx,cy=beam.center
        for x in sorted({p[0] for p in beam.points}):
            member((x,cy-beam.width/2),(x,cy+beam.width/2))
        for y in sorted({p[1] for p in case.hooks}):
            member((cx-beam.length/2,y),(cx+beam.length/2,y))
    for x,y,z in beam.points:
        pos,anchor=pt(x,y,z),pt(x,y,bz)
        fig.add(Line(*pos,*anchor,LAYER_RIGGING),Circle(*anchor,1.25,LAYER_TRACE_CENTER),
                Circle(*pos,1.15,LAYER_RIGGING,filled=True))
    for i, (hook,col) in enumerate(zip(case.hooks,(LAYER_TRACE_A,LAYER_TRACE_B))):
        x,y=pt(*hook,bz)
        if case.independent:
            x,y=pt(*hook,bz+case.upper_rise(i))
            for eye in case.upper_eyes(i):
                fig.add(Line(*pt(*eye,bz),x,y,col))
            fig.add(Circle(x,y,1.5,col))
            lift=19
        else:
            fig.add(Circle(x,y,1.65,col,filled=True))
            lift=34
        fig.add(Line(x,y,x,y+lift,col))
        dim.arrow(fig,x,y+lift,0,1,size=4,layer=col)
        label=Text(x,y+lift+9,f"U{'AB'[i]}   {state['total']*result['shares'][i]*9.80665:.2f} kN",height=3.9,
                   align=ALIGN_CENTER,layer=col)
        fig.add(place_label(fig,nearby_labels(label),bounds=(32,54,253,259)) or label)
    for i,p in enumerate(beam.points,1):
        x,y=pt(*p)
        label=Text(x+3,y-2,f"P{i}",height=3.5,layer=LAYER_RIGGING)
        fig.add(place_label(fig,nearby_labels(label),bounds=(32,55,253,246)) or label)
    fig.add(Line(256,58,256,268,LAYER_THIN),Text(266,266,"吊钩处分担静载与起重机荷载",height=4.6))
    for i,col in enumerate((LAYER_TRACE_A,LAYER_TRACE_B)):
        y=252-27*i
        fig.add(Text(266,y,f"{'AB'[i]} 机    {result['shares'][i]:.2%}    /    静载 {state['total']*result['shares'][i]:.3f} t",height=4.2,layer=col),
                Text(266,y-10,f"计算总起重量 {result['loads'][i]:.3f} t（含钩组）",height=3.5))
    if case.independent:
        for i,check in enumerate(state["bars"]):
            desc=f"上索夹角 {check['angle']:g}°，每肢" if check['angle'] else "单肢上索"
            fig.add(Text(266,233-27*i,f"{desc}静拉力 {check['upper_kn']:.2f} kN（不计上索自重）",height=3.2))
        fig.add(Line(266,201,401,201,LAYER_THIN),Text(266,196,"四根垂直下索 · 静拉力",height=4.5),
                Text(266,184,"梁 / 吊点",height=3.4),Text(298,184,"图示长度 / m",height=3.4),
                Text(337,184,"吊物端 / kN",height=3.4),Text(375,184,"梁端 / kN",height=3.4))
        for i,p in enumerate(state["lower"]):
            y=173-i*11
            fig.add(Text(266,y,f"{p['tag']}   P{i+1}",height=3.8,layer=LAYER_RIGGING),
                    Text(298,y,f"{p['length']:.3f}",height=3.7),
                    Text(337,y,f"{p['force_kn']:.2f}",height=3.7),
                    Text(375,y,f"{p['top_kn']:.2f}",height=3.7))
        fig.add(Line(266,131,401,131,LAYER_THIN),Text(266,124,"独立吊梁 · 梁下计算载荷与额定载荷",height=4.4))
        for i,(bar,check) in enumerate(zip(beam.bars,state["bars"])):
            y=111-i*26
            rating=f"{bar.rating:g} t" if bar.rating else "未提供"
            fig.add(Text(266,y,f"{check['name']}   ·   P{bar.pins[0]}、P{bar.pins[1]}   ·   梁长 {bar.length:g} m   ·   自重 {bar.mass:g} t",height=3.8),
                    Text(266,y-10,f"计算 {check['demand']:.3f} t    /    额定 {rating}    ·    {check['status']}",height=3.8,
                         layer=LAYER_TRACE_CENTER if check['status']=="满足" else LAYER_RIGGING))
        fig.add(Text(36,46,f"吊物 {case.mass:g} t    ·    下索具合计 {sum(beam.lower_rigging):g} t    ·    吊钩水平间距 {math.dist(*case.hooks):.3f} m",height=3.6),
                Text(36,35,"两根横梁分别悬吊，梁间无连接。各梁按上吊点和自重位置单独取矩。",height=3.4),
                Text(36,24,"按水平同步、吊索竖直计算。图示构造与长度仅供核对布置，吊耳、梁体及不同步影响另核。",height=3.3))
        clear_annotation_lines(fig)
        return fig
    fig.add(Line(266,203,401,203,LAYER_THIN),Text(266,196,"四根下索的静力可行范围",height=4.5),
            Text(266,184,"编号",height=3.4),Text(292,184,"图示长度 / m",height=3.4),
            Text(349,184,"吊物端索力 / kN",height=3.4))
    for i,p in enumerate(state["lower"]):
        y=173-i*11
        fig.add(Text(266,y,f"P{i+1}",height=3.8,layer=LAYER_RIGGING),
                Text(292,y,f"{p['length']:.3f}",height=3.7),
                Text(349,y,f"{p['min_kn']:.2f} ～ {p['max_kn']:.2f}",height=3.7))
    rating = f"{beam.rating:g} t" if beam.rating is not None else "未提供"
    fig.add(Line(266,131,401,131,LAYER_THIN),
            Text(266,124,f"吊物 {case.mass:g} t    ·    梁自重 {beam.mass:g} t    ·    下索具合计 {sum(beam.lower_rigging):g} t",height=3.6),
            Text(266,112,f"梁框 {beam.length:g} × {beam.width:g} m    ·    上吊点间距 {math.dist(*case.hooks):.3f} m",height=3.6),
            Text(266,100,f"梁下计算载荷 {state['demand']:.3f} t",height=3.6),
            Text(266,88,f"本布置额定载荷 {rating}    ·    {state['status']}",height=4.1,
                 layer=LAYER_TRACE_CENTER if state["status"]=="满足" else LAYER_RIGGING),
            Text(36,46,"青色为平衡梁，纵横构件仅作示意。四根下索分别垂直连接 P1 至 P4。",height=3.3),
            Text(36,35,"四索受力不唯一，各索极值不一定同时出现。实际索力须结合刚度、索长及调平复核。",height=3.2),
            Text(36,24,"图示按两机同步、梁与吊物水平计算。梁体、吊耳及不同步影响另核。",height=3.2))
    clear_annotation_lines(fig)
    return fig


def sheets(case, result, *, meta=None):
    corners = [(x*case.length/2,y*case.width/2) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    pages = (statics(case, result, corners, meta=meta), trajectory(case, result, corners, meta=meta),
            crane_elevation(case, result, 0, meta=meta), crane_elevation(case, result, 1, meta=meta))
    return (*pages,beam_forces(case,result,meta=meta)) if case.beam else pages
