"""Independent straight legs and rigid beam bodies, coordinates in metres."""
from itertools import combinations
import math

import numpy as np

from liftcalc.core.errors import InputError

from .suspension import G


def _solve(bodies, legs):
    """Enumerate nonnegative vertices of the small force/moment equilibrium system.

    Each column is a single tension, applied in opposite directions at the two
    attachments. No constraint equates tensions across a pin or between bars.
    """
    mat = np.zeros((6*len(bodies), len(legs)))
    rhs = np.zeros(len(mat))
    for i, (_, mass) in enumerate(bodies):
        rhs[6*i+2] = mass
    for col, (start, end, origin, target) in enumerate(legs):
        line = np.subtract(end, start)
        unit = line / np.linalg.norm(line)
        for index, pt, force in ((origin,start,unit),(target,end,-unit)):
            if index is not None:
                arm = np.subtract(pt,bodies[index][0])
                mat[6*index:6*index+6,col] = np.r_[force,np.cross(arm,force)]
    rank = np.linalg.matrix_rank(mat, tol=1e-9)
    vertices = []
    tol = max(1, max(rhs))*1e-8
    for cols in combinations(range(len(legs)), rank):
        t = np.zeros(len(legs))
        v, _, r, _ = np.linalg.lstsq(mat[:,cols],rhs,rcond=1e-10)
        if r != rank or min(v) < -tol:
            continue
        t[list(cols)] = np.maximum(0,v)
        if max(abs(mat@t-rhs)) <= tol and not any(np.allclose(t,o,rtol=0,atol=tol) for o in vertices):
            vertices.append(t)
    if not vertices or min(np.max(vertices,axis=0))<=tol:
        return None
    return list(zip(np.mean(vertices,axis=0).tolist(),np.min(vertices,axis=0).tolist(),
                    np.max(vertices,axis=0).tolist(),strict=True))


def symmetric_spacings(load, spec, pins, along):
    """Solve projected top and bottom half-spacings of two freely hanging bars.

    Assume uniform bars with CG midway between upper and lower pin planes.
    For each bar, horizontal force balance requires (d-b)/l = r*a/u.
    Roll moment balance requires b-a = 2*h*r*a/((1+r)*u).
    Verify all 3D equilibrium equations independently after reconstruction.
    """
    axis = int(not along)
    origin = [load["cg"]["x"],load["cg"]["y"]]
    d = pins[0][1-axis]-origin[1-axis]
    x = pins[0][axis]-origin[axis]
    for p,(i,j) in zip(pins,((1,1),(-1,1),(1,-1),(-1,-1)),strict=True):
        if (abs(p[axis]-origin[axis]-i*x)>1e-7 or abs(p[1-axis]-origin[1-axis]-j*d)>1e-7
                or abs(p[2]-pins[0][2])>1e-7 or min(d,x)<=0):
            raise InputError("自动估算两梁间距要求四点同高且关于重心对称，或改用实测间距")
    h = spec.layout.height_m
    l = load["height_m"]/2+spec.rise_m-h-pins[0][2]
    r = 1+spec.mass_t/load["weight_t"]
    lo,hi = 0.,d
    for _ in range(60):
        a = (lo+hi)/2
        u = (math.sqrt(3)*math.hypot(spec.upper_span_m/2,a) if load["sling_height_derived"]
             else load["sling_height_m"]-spec.rise_m)
        b = a + 2*h*r*a/((1+r)*u)
        if b+r*a*l/u>d:
            hi=a
        else:
            lo=a
    return 2*a, 2*b


def configure(load, spec):
    layout = spec.layout
    beam = load["spreader"]
    frame = layout.kind == "frame"
    twin = layout.count == 2
    basket = layout.connection == "basket"
    along = layout.direction == "x"
    span = spec.upper_span_m
    if (layout.kind != "small" and twin) or (frame and span):
        raise InputError("请核对吊梁类型、梁数量和上吊点数量")
    if not frame and (not span or max(span,layout.lower_span_m)>layout.length_m):
        raise InputError("扁担梁上、下挂点间距不可超过梁长")
    if not twin and (layout.auto_spacing or layout.upper_spacing_m):
        raise InputError("两梁间距仅用于双根小扁担梁")
    if twin and not layout.auto_spacing and layout.spacing_m<=layout.width_m:
        raise InputError("两根独立梁的中心距必须大于梁宽")
    if load["weight_t"]<=0:
        raise InputError("吊物质量须大于零")
    if spec.rise_m<=layout.height_m:
        raise InputError("上挂点距顶面高度须大于上下挂点高差")
    cx,cy,cz = (load["cg"][key] for key in "xyz")
    half = load["height_m"]/2
    z = half+spec.rise_m
    low = z-layout.height_m
    def point(u,v,h):
        return (cx+u,cy+v,h) if along else (cx+v,cy+u,h)
    pins = [tuple(p[k] for k in "xyz") for p in beam["lower"]]
    dirs = [(1,1),(-1,1),(1,-1),(-1,-1)]
    if basket:
        axis = 0 if along else 1
        edge = load["width_m" if along else "length_m"]/2
        bands = []
        for i in (0,1):
            a,b = pins[i],pins[i+2]
            if (abs(a[axis]-b[axis])>1e-7 or abs(a[1-axis]-edge)>1e-7 or abs(b[1-axis]+edge)>1e-7
                    or max(abs(a[2]-half),abs(b[2]-half))>1e-7
                    or abs(a[axis])>load["length_m" if along else "width_m"]/2):
                raise InputError("托底吊带两端应位于同一截面的两侧顶边")
            bands.append(dict(length=2*load["height_m"]+2*edge,
                              path=[a,(*a[:2],-half),(*b[:2],-half),b]))
        beam["bands"]=bands
    lower_gap = layout.spacing_m
    upper_gap = layout.upper_spacing_m or lower_gap
    if twin and layout.auto_spacing:
        upper_gap,lower_gap = symmetric_spacings(load,spec,pins,along)
    if twin and min(upper_gap,lower_gap)<=layout.width_m:
        raise InputError("两根独立吊梁的投影重叠，请复核梁宽与间距")
    if frame:
        span_x,span_y = (layout.length_m,layout.width_m) if along else (layout.width_m,layout.length_m)
        if any(abs(x-cx)>span_x/2+1e-7 or abs(y-cy)>span_y/2+1e-7 for x,y,_ in pins):
            raise InputError("框架梁外形未覆盖全部下挂点，请调整尺寸")
        joins=[(x,y,low) for x,y,_ in pins]
        upper=[point(i*layout.length_m/2,j*layout.width_m/2,z) for i,j in dirs]
        centers=[0.]
    else:
        centers=[lower_gap/2,-lower_gap/2] if twin else [0.]
        joins=[point(i*layout.lower_span_m/2,centers[n//2 if twin else 0],low)
               for n,(i,_) in enumerate(dirs)]
        top_centers=[upper_gap/2,-upper_gap/2] if twin else [0.]
        upper=[point(i*span/2,v,z) for v in top_centers for i in (1,-1)]
        for n,(pin,(i,j)) in enumerate(zip(pins,dirs,strict=True)):
            dx,dy=pin[0]-cx,pin[1]-cy
            u,v=(dx,dy) if along else (dy,dx)
            if i*u<=0 or j*v<=0:
                raise InputError(f"P{n+1} 与对应挂孔方向不一致，请按前后及左右分组，避免交叉")
        beam["upper_span_m"]=span
    gaps=[]
    for n,(p,q) in enumerate(zip(pins,joins,strict=True),1):
        if p[2]>=half:
            continue
        frac=(half-p[2])/(q[2]-p[2])
        gap=max(min(abs(p[j]),math.copysign(1,p[j])*(p[j]+frac*(q[j]-p[j])))-load[key]/2
                for j,key in enumerate(("length_m","width_m")))
        if gap*1000<=(spec.envelope_radius_mm or 0)+1e-8:
            raise InputError(f"T{n} 下索在顶边处与吊物或附件包络相交，请调整挂点或提高吊梁")
        gaps.append(gap*1000)
    beam["min_side_offset_mm"]=min(gaps,default=None)
    name={"frame":"框架梁","large":"大扁担梁","small":"小扁担梁"}[layout.kind]
    label=name+(" · 双根" if twin else " · 单根")+("纵向" if along else "横向")+(" · 托底" if basket else " · 表面挂点")
    bars=[[point(i*layout.length_m/2,v,z) for i in (-1,1)] for v in centers]
    if frame:
        bars=[[point(i*layout.length_m/2,j*layout.width_m/2,z) for i,j in (dirs[0],dirs[1],dirs[3],dirs[2],dirs[0])]]
    beam.update(layout=layout.model_dump(),label=label,joins=joins,bars=bars)
    if twin:
        beam["layout"].update(spacing_m=lower_gap,upper_spacing_m=upper_gap)
        beam["top_bars"]=[[point(i*layout.length_m/2,v,z) for i in (-1,1)] for v in top_centers]
        centers=[(v+w)/2 for v,w in zip(centers,top_centers,strict=True)]
    auto=load["sling_height_derived"]
    height=math.sqrt(3)*max(math.dist(p[:2],(cx,cy)) for p in upper) if auto else load["sling_height_m"]-spec.rise_m
    hook=(cx,cy,z+height)
    wt=load["weight_t"]+beam["mass_t"]
    bodies=[((cx,cy,cz),load["weight_t"])]+[(point(0,v,(low+z)/2),beam["mass_t"]/layout.count) for v in centers]
    legs=[(p,q,0,1+(i//2 if twin else 0)) for i,(p,q) in enumerate(zip(pins,joins,strict=True))]
    legs.extend((p,hook,1+(i//2 if twin else 0),None) for i,p in enumerate(upper))
    forces=_solve(bodies,legs)
    if forces is None:
        load["balance_issue"] = (label+"在当前水平布置下无法使吊物和每根梁分别静力平衡并保持各索受拉。"
                         +("两梁上索向内拉，须核对两梁间距、下索向外分力和各梁力矩。" if twin else "请核对重心、上下挂点和钩高。"))
        forces = [(None,None,None)]*len(legs)
    for i,row in enumerate(beam["lower"]):
        p,q=legs[i][:2]
        f,l,h=forces[i]
        row.update(length=math.dist(p,q),angle_deg=math.degrees(math.atan2(math.dist(p[:2],q[:2]),q[2]-p[2])),
                   force_kn=None if f is None else f*G,min_kn=None if l is None else l*G,max_kn=None if h is None else h*G)
    rows=[]
    for i,p in enumerate(upper):
        run=math.dist(p[:2],hook[:2])
        length=math.hypot(run,height)
        f,l,h=forces[4+i]
        rows.append(dict(index=i+1,name=f"U{i+1}",x=p[0],y=p[1],run=run,length=length,
                         angle_deg=math.degrees(math.atan2(run,height)),force_t=f,share=None if f is None else f*height/length/wt,
                         equilibrium_min_kn=None if l is None else l*G,equilibrium_max_kn=None if h is None else h*G))
    angle,i,j=max((math.degrees(math.acos(max(-1.,min(1.,float(np.dot(np.subtract(hook,upper[i]),
                     np.subtract(hook,upper[j])))/(rows[i]["length"]*rows[j]["length"]))))),i+1,j+1)
                  for i,j in combinations(range(len(rows)),2))
    notes=[label+"。每根索单独受拉，按吊物和各梁分别平衡求解。名义拉力取可行顶点平均值，未计索具自重偏心及弹性。",
           "梁体、吊耳、上下挂孔、稳定性及厂家允许挂法须另行复核。"]
    if not (frame or twin):
        def lower_angle(i,j):
            first = np.subtract(pins[i],joins[i])
            second = np.subtract(pins[j],joins[j])
            cosine = float(np.dot(first,second))/(math.hypot(*first)*math.hypot(*second))
            return math.degrees(math.acos(max(-1.,min(1.,cosine))))
        angle_low,pair = max((lower_angle(i,i+2),[i+1,i+3]) for i in range(2))
        beam.update(included_angle_deg=angle_low,governing_pair=pair)
        notes.append(f"共用下挂孔的 T{pair[0]} 与 T{pair[1]} 空间夹角最大，为 {angle_low:.2f}°。")
    if twin:
        notes.append(f"两梁上、下挂点沿 {'Y' if along else 'X'} 轴间距分别为 {upper_gap:.3f} m 和 {lower_gap:.3f} m。按等重梁、梁重心在上下挂点中间计算。"
                     + ("间距按对称自由悬挂估算，须复核实物孔距和倾斜条件。" if layout.auto_spacing else "间距取输入值。"))
    if "balance_issue" in load:
        notes[0]=load["balance_issue"]+"仅显示几何，不给出静力拉力或据此选型。"
    if basket:
        notes.append("托底按矩形包络及固定接触位置计算，吊带展开长未含端部余量。带内张力、防滑与局部承压待核。")
    if gaps and not spec.envelope_radius_mm:
        notes.append("未提供附件包络半径，净距待核。")
    hook_h=load["clearance_m"]+half+hook[2]
    load.update(slings=rows,notes=notes,sling_height_m=spec.rise_m+height,required_lift_height_m=hook_h,
                hook_height_m=hook_h,included_angle_deg=angle,angle_ok=angle<=60+1e-9,governing_pair=[i,j],
                max_force_t=None if "balance_issue" in load else max(s["force_t"] for s in rows),
                min_force_t=None if "balance_issue" in load else min(s["force_t"] for s in rows),
                max_angle_deg=max(s["angle_deg"] for s in rows),min_angle_deg=min(s["angle_deg"] for s in rows))
