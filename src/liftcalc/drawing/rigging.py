"""Single-crane A3 rigging sheets. All geometry in m, paper coordinates in mm."""
import math

from liftcalc.lifting.suspension import geometry

from . import dim
from .beam_paths import draw_bands, draw_body, paths
from .annotation import clear_annotation_lines, nearby_labels, place_label
from .primitives import Circle, Figure, Line, Polyline, Text
from .sheet import Sheet, draw_frame, draw_zones, text_in_band, title_block
from .style import SCALE_LADDER

FORCE = "TRACE_A"
SLING = "RIGGING"
BEAM = "TRACE_CENTER"


def page(result, number, title, kind, total, denominator=None):
    paper = Sheet(420, 297)
    fig = Figure(title, paper.width, paper.height)
    meta = result.aux.get("case", {}).get("meta") or {}
    fig.meta.update(kind=kind, scale_denom=denominator, code=f"S-{number:02d}")
    draw_frame(fig, paper)
    title_block(fig, paper, title=title, subtitle="A3", drawing_no=fig.meta["code"],
                scale_text=f"1:{denominator}" if denominator else "示意",
                project=meta.get("project") or "单机吊装", designer=meta.get("author") or "",
                date=meta.get("date") or "", sheet_no=f"{total[0]}/{total[1]}")
    draw_zones(fig,paper,[(25,5,415,42)])
    fig.add(Text(35,281,title,4.7),Line(34,272,406,272,"THIN"))
    return fig


def notes(fig, lines):
    for i,s in enumerate(lines):
        text_in_band(fig,35,33-i*6.8,6,s,2.8,layer="NOTE",max_width=222)


def table(fig, top, rows, widths, left=36, step=8):
    x1 = left + sum(widths)
    for i,row in enumerate(rows):
        y = top-i*step
        fig.add(Line(left,y,x1,y,"THIN" if i>1 else "OUTLINE"))
        x = left
        for s,w in zip(row,widths,strict=True):
            if i==0:
                fig.add(Line(x,top,x,top-len(rows)*step,"THIN"))
            text_in_band(fig,x+w/2,y-step,step,str(s),3.05 if not i else 2.95,
                         align="center",layer="TEXT" if i else BEAM,max_width=w-2)
            x += w
    fig.add(Line(x1,top,x1,top-len(rows)*step,"THIN"),
            Line(left,top-step*len(rows),x1,top-step*len(rows)))


def label(fig, point, text, layer="TEXT", bounds=None, size=3):
    x,y = point
    choices = (Text(x+i,y+j,text,size,layer,"center") for i,j in
               [(0,6),(0,-3),(6,3),(-6,3),(6,7),(-6,7),(6,-3),(-6,-3)])
    for seq in (choices, nearby_labels(Text(x,y,text,size,layer,"center"))):
        t = place_label(fig,seq,bounds=bounds)
        if t:
            fig.add(t)
            return


def arrow(fig, a, b, layer=FORCE):
    d = math.dist(a,b)
    if d < .1:
        return
    fig.add(Line(*a,*b,layer))
    dim.arrow(fig,*b,(b[0]-a[0])/d,(b[1]-a[1])/d,size=min(d*.3,3.3),layer=layer)


def box(fig, corners):
    for face in (corners[:4],corners[4:]):
        fig.add(Polyline(tuple(face)))
    for a,b in zip(corners,corners[4:]):
        if math.dist(a,b) > .001:
            fig.add(Line(*a,*b))


def beam_plan(fig, pts, eyes=None):
    x,y = (sum(q[i] for q in pts)/len(pts) for i in (0,1))
    order = sorted(pts,key=lambda q:math.atan2(q[1]-y,q[0]-x))
    fig.add(Polyline(tuple(order), True, BEAM))
    if eyes:
        a,b = eyes
        fig.add(Line(*a,*b,BEAM))
        for p in pts:
            fig.add(Line(*min(eyes,key=lambda q:math.dist(p,q)),*p,BEAM))


def lower_keys(beam):
    if not beam.get("layout"):
        return ["B1", "B2", "B3", "B4"]
    # Two separate legs can share the same physical hole.
    keys = {}
    return [keys.setdefault(tuple(p), f"K{len(keys)+1}") for p in beam["joins"]]


def beam_weights(beam, cg):
    if not beam.get("layout"):
        return [(cg, "W梁")]
    z = beam["joins"][0][2] + beam["layout"]["height_m"]/2
    if len(beam["bars"]) == 1:
        return [((*cg[:2],z), "W梁")]
    weights = []
    for i,(top,base) in enumerate(zip(beam["top_bars"],beam["bars"],strict=True),1):
        x,y,_ = (sum(axis)/4 for axis in zip(*top,*base))
        weights.append(((x,y,z), f"W梁{i}"))
    return weights


def force_view(fig, load, *, beam_only=False):
    corners,pins,upper,hook,cg = geometry(load)
    beam = load.get("spreader")
    join = (beam or {}).get("joins") or [(x,y,upper[0][2]) for x,y,_ in pins]
    # Match the axonometric projection used by the existing 3D load drawing.
    from .load3d import _project
    def project(p):
        return _project(*p)

    outline = [p for line in paths(beam) for p in line] if beam_only and beam.get("layout") else []
    cloud = [project(p) for p in (join+upper+outline if beam_only else corners+pins)]
    (l,r),(b,t) = [(min(v),max(v)) for v in zip(*cloud)]
    k = min(98/max(.01,r-l),70/max(.01,t-b))
    def xy(p):
        x,y = project(p)
        return (338+k*(x-(l+r)/2), 180+k*(y-(b+t)/2))
    if beam_only:
        if beam.get("layout"):
            draw_body(fig,beam,xy)
        else:
            beam_plan(fig,list(map(xy,join)),list(map(xy,upper)) if len(upper)==2 else None)
        cg = (*cg[:2],upper[0][2])
    else:
        box(fig,list(map(xy,corners)))
        if beam:
            draw_bands(fig,beam,xy)
    marks = []
    def vector(p,q,name):
        a = xy(p)
        x,y = xy(q)
        d = math.dist(a,(x,y))
        if d < .001:
            marks.append((a,name+"⊙"))
            return
        tip = (a[0]+(x-a[0])*min(.95,25/d),a[1]+(y-a[1])*min(.95,25/d))
        fig.add(Circle(*a,.85,SLING,filled=True))
        layer = SLING if beam_only and name.startswith("T") else FORCE
        arrow(fig,a,tip,layer)
        marks.append((tip,name))
    for i,p in enumerate(pins):
        if beam_only:
            vector(join[i],p,f"T{i+1}")
        else:
            vector(p,join[i] if beam else hook,f"T{i+1}" if beam else f"S{i+1}")
    if beam_only:
        for i,p in enumerate(upper):
            vector(p,hook,f"U{i+1}")
    weights = beam_weights(beam,cg) if beam_only else [(cg,"W物")]
    for p,_ in weights:
        x,y = xy(p)
        fig.add(Circle(x,y,1.25,SLING))
        arrow(fig,(x,y),(x,y-19),SLING)
    bounds = (267,122,405,250)
    for point,name in marks:
        label(fig,point,name,SLING if beam_only and name.startswith("T") else FORCE,bounds,3.3)
    for p,name in weights:
        x,y = xy(p)
        label(fig,(x,y-19),name,SLING,bounds)
    mass = beam["mass_t"] if beam_only else load["weight_t"]
    fig.add(Text(336,265,"吊梁受力轴测图" if beam_only else "吊物受力轴测图",4,"TEXT","center"),
            Text(336,256,"力箭头仅示方向 · 轴测图不按比例",2.9,"NOTE","center"),
            Text(336,111,f"{'两梁总' if len(weights)==2 else '梁' if beam_only else '吊物'}重力 W = {mass*9.80665:.2f} kN",3,SLING,"center"))


def sling_rows(load):
    beam = load.get("spreader")
    out = [("索号","连接端点","索长 / m","与竖直夹角","名义拉力 / kN","静力范围 / kN","竖向分力 / kN","水平分力 / kN")]
    keys = lower_keys(beam) if beam else []
    for s in beam["lower"] if beam else load["slings"]:
        i = s["index"]
        f = s["force_kn"] if beam else s["force_t"]*9.80665
        a = s.get("angle_deg",0)
        lo = s["min_kn"] if beam else s["equilibrium_min_kn"]
        hi = s["max_kn"] if beam else s["equilibrium_max_kn"]
        if f is None:
            out.append((f"T{i}",f"P{i} — {keys[i-1]}",f"{s['length']:.3f}",f"{a:.2f}°","未平衡","—","—","—"))
            continue
        out.append((f"T{i}" if beam else f"S{i}",f"P{i} — "+(keys[i-1] if beam else "H"),f"{s['length']:.3f}",f"{a:.2f}°",
                    f"{f:.2f}",f"{lo:.2f} ~ {hi:.2f}",f"{f*math.cos(math.radians(a)):.2f}",
                    f"{f*math.sin(math.radians(a)):.2f}"))
    return out


def rigging(result,total):
    load = result.aux["load"]
    pose, beam = load.get("pose"),load.get("spreader")
    corners,pins,upper,hook,cg = geometry(load)
    points = corners+pins+upper+[hook]
    if beam and beam.get("layout"):
        points.extend(p for line in paths(beam) for p in line)
    (x0,x1),(y0,y1),(z0,z1) = [(min(v),max(v)) for v in zip(*points)]
    limit = min(166/(x1-x0+y1-y0),116/(z1-z0+y1-y0))
    n = next((s for s in sorted((5,10,15,20,25,30,40,75,*SCALE_LADDER)) if 1000/s<=limit),math.ceil(1000/limit))
    k = 1000/n
    fig = page(result,2,"吊索布置及吊物受力图","rigging",total,n)
    mode = beam.get("label","吊梁 · 垂直下索") if beam else "等长吊索 · 自由悬吊" if pose else "调平吊索 · 水平假定"
    fig.add(Text(405,281,mode,3.6,BEAM,"right"),Line(262,271,262,104,"THIN"))
    left = 148-(k*(x1-x0+y1-y0)+36)/2
    right = left+k*(x1-x0)
    end = right+36
    base = 116+k*(y1-y0)
    bottom = base+24
    top = bottom+k*(z1-z0)
    front = lambda p:(left+(p[0]-x0)*k,bottom+(p[2]-z0)*k)
    side = lambda p:(end+(y1-p[1])*k,bottom+(p[2]-z0)*k)
    plan = lambda p:(left+(p[0]-x0)*k,base+(p[1]-y1)*k)
    for y in (bottom,bottom+k*(max(p[2] for p in corners)-z0)):
        dim.dashed(fig,(right+2,y),(end-2,y),layer="THIN")
    for x in (left,right):
        dim.dashed(fig,(x,base+2),(x,bottom-2),layer="THIN")
    for p in (y0,y1):
        x,y = side((0,p,0))[0],plan((0,p,0))[1]
        dim.dashed(fig,(right+2,y),(x,y),layer="THIN")
        dim.dashed(fig,(x,y),(x,bottom-2),layer="THIN")
    dim.dashed(fig,(end,base),(end+k*(y1-y0),116),layer="THIN")
    marks = []
    for view in (front,side,plan):
        box(fig,list(map(view,corners)))
        h = view(hook)
        if beam:
            joins = beam.get("joins") or [(x,y,upper[0][2]) for x,y,_ in pins]
            for pin,q in zip(pins,joins):
                if view!=plan or (beam.get("layout") and math.dist(view(pin),view(q))>.01):
                    fig.add(Line(*view(pin),*view(q),SLING))
            if beam.get("layout"):
                draw_body(fig,beam,view)
                draw_bands(fig,beam,view)
            elif view==plan:
                beam_plan(fig,list(map(view,joins)),list(map(view,upper)) if len(upper)==2 else None)
            else:
                xs = [view(q)[0] for q in joins+upper]
                by = view(upper[0])[1]
                fig.add(Polyline(((min(xs),by-1),(max(xs),by-1),(max(xs),by+1),(min(xs),by+1)),True,BEAM))
        for j,q in enumerate(upper,1):
            if view==plan and beam and beam.get("layout"):
                continue
            fig.add(Line(*view(q),*h,SLING))
            if beam and len(upper)==2 and view==(side if beam.get("layout",{}).get("direction")=="y" else front):
                fig.add(Circle(*view(q),.85,BEAM,filled=True))
                marks.append((view(q),f"U{j}"))
        for i,q in enumerate(pins):
            fig.add(Circle(*view(q),.8,SLING,filled=True))
            if view==plan:
                marks.append((view(q),f"P{i+1}"))
        if view != plan:
            dim.dash_dot(fig,h,view(cg),layer="CENTER")
            fig.add(Circle(*h,1.2))
            marks.append((h,"H"))
        fig.add(Circle(*view(cg),1.45),Circle(*view(cg),.55,filled=True))
        marks.append((view(cg),"G"))

    mid = (left+right)/2
    fig.add(Text(mid,266,"主视图 · +X 向右",3.5,"TEXT","center"),
            Text(end+k*(y1-y0)/2,266,"左视图",3.5,"TEXT","center"),
            Text(mid,base+12,"俯视图 · 省略上索" if beam and beam.get("layout") else "俯视图",3.5,"TEXT","center"))
    dim.h_dim(fig,left,right,106,f"{(x1-x0)*1000:.0f}",ref_y=116,height=2.7)
    dim.h_dim(fig,end,end+(y1-y0)*k,bottom-10,f"{(y1-y0)*1000:.0f}",ref_y=bottom,height=2.7)
    dim.v_dim(fig,bottom,top,left-12,f"{(z1-z0)*1000:.0f}",ref_x=left,height=2.7)
    for pos,name in marks:
        label(fig,pos,name,bounds=(34,101,259,260))
    force_view(fig,load)
    fig.add(Text(336,119, "T1～T4 与下索对梁的作用力等大反向" if beam else "S1～S4 沿各自吊索指向钩心 H",
                 2.95,"NOTE","center"))
    table(fig,96,sling_rows(load),[31,43,36,44,50,59,53,52],step=9)
    details = (f"倾角 {pose['tilt']:.3f}°，长向高差 {pose['dx']*1000:+.0f} mm，宽向高差 {pose['dy']*1000:+.0f} mm。"
               if pose else "当前水平姿态未平衡，不列索力。" if load.get("balance_issue") else "独立下索 T1～T4 各自接入梁下挂点，详见 S-03。" if beam else "按吊物水平、钩心位于重心铅垂线上计算。")
    notes(fig,[f"1. {mode}。{details}",
               f"2. 钩心最大索间夹角 {load['included_angle_deg']:.2f}°。H 吊钩中心，G 吊物重心，P1～P4 吊点。尺寸为投影包络，单位 mm。",
               "3. 各索静力界限独立求取，不可同时取最大值。分力列为名义值，不含动载及吊索自重。"])
    clear_annotation_lines(fig)
    return fig


def beam_sheet(result,total):
    load = result.aux["load"]
    beam = load["spreader"]
    _,pins,upper,hook,cg = geometry(load)
    joins = beam.get("joins") or [(x,y,upper[0][2]) for x,y,_ in pins]
    outline = [p for line in paths(beam) for p in line] if beam.get("layout") else []
    # Keep the beam axis horizontal in both views. Coordinates in the table
    # and the independent axonometric projection remain in the cargo frame.
    cross = beam.get("layout",{}).get("direction") == "y"
    axis = 1 if cross else 0
    def local(p):
        return (p[1],-p[0]) if cross else (p[0],p[1])
    (x0,x1),(y0,y1) = [(min(v),max(v)) for v in zip(*map(local,joins+upper+outline))]
    limit = min(170/(x1-x0),46/(y1-y0))
    n = next((s for s in sorted((5,10,15,20,25,30,40,75,*SCALE_LADDER)) if 1000/s<=limit),math.ceil(1000/limit))
    k = 1000/n
    fig = page(result,3,"吊梁布置及受力图","beam",total,n)
    fig.add(Text(405,281,beam.get("label", f"{len(upper)} 根上索 · 4 根垂直下索"),3.6,BEAM,"right"),
            Line(262,271,262,104,"THIN"), Text(146,265,"吊梁受力侧视图 · +Y 向右" if cross else "吊梁受力主视图",3.6,"TEXT","center"),
            Text(146,169,"吊点布置俯视图 · +Y 向右，−X 向上" if cross else "吊点布置俯视图",3.6,"TEXT","center"))
    def paper_x(u):
        return 146+k*(u-(x1+x0)/2)
    def plan(q):
        u,v = local(q)
        return paper_x(u),137+k*(v-(y1+y0)/2)
    l,r = paper_x(x0),paper_x(x1)
    if beam.get("layout"):
        draw_body(fig,beam,plan)
        draw_body(fig,beam,lambda p:(plan(p)[0],215+(p[2]-upper[0][2])*k))
    else:
        beam_plan(fig,list(map(plan,joins)),list(map(plan,upper)) if len(upper)==2 else None)
        fig.add(Polyline(((l,211),(r,211),(r,215),(l,215)),True,BEAM))
    marks = []
    keys = lower_keys(beam)
    for pts,prefix in ((joins,"B"),(upper,"U")):
        groups = {}
        for i,p in enumerate(pts,1):
            groups.setdefault(p[axis],[]).append(str(i))
            fig.add(Circle(*plan(p),1.55 if prefix=="U" else .8,
                           FORCE if prefix=="U" else SLING,filled=prefix=="B"))
            if prefix=="B" and keys[i-1] not in keys[:i-1]:
                marks.append((plan(p),keys[i-1]))
            elif prefix=="U" and (len(upper)==2 or beam.get("layout")):
                marks.append((plan(p),prefix+str(i)))
        for x,inds in groups.items():
            a = paper_x(x)
            if prefix=="U":
                length = math.hypot(hook[axis]-x,hook[2]-upper[0][2])
                tip = a+25*(hook[axis]-x)/length,215+25*(hook[2]-upper[0][2])/length
                arrow(fig,(a,215),tip)
                marks.append((tip,"U"+"/".join(inds)))
            else:
                by = 215-k*(upper[0][2]-joins[0][2]) if beam.get("layout") else 211
                directions = set()
                for i in inds:
                    pin = pins[int(i)-1]
                    dx,dz = pin[axis]-x, joins[0][2]-pin[2]
                    length = math.hypot(dx,dz)
                    directions.add((dx/length,dz/length))
                for du,dz in sorted(directions):
                    arrow(fig,(a,by),(a+20*du,by-20*dz),SLING)
                marks.append(((a,by-20),"T"+"/".join(inds)))
    weights = {}
    for p,name in beam_weights(beam,cg):
        g = plan(p)[0]
        y = 215+k*(p[2]-upper[0][2]) if beam.get("layout") else 213
        weights[g] = (y,"W梁1/2" if g in weights else name)
    for g,(y,name) in weights.items():
        arrow(fig,(g,y),(g,179),SLING)
        marks.append(((g,179),name))
    dim.h_dim(fig,l,r,251,f"{(x1-x0)*1000:.0f}",ref_y=215,height=2.9)
    dim.v_dim(fig,137-k*(y1-y0)/2,137+k*(y1-y0)/2,l-12,
              f"{(y1-y0)*1000:.0f}",ref_x=l,height=2.9)
    for pos,name in marks:
        label(fig,pos,name,bounds=(35,101,258,259))
    force_view(fig,load,beam_only=True)
    rows = [("上索","梁端 X / Y (m)","索长 / m","与竖直夹角","名义拉力 / kN","静力范围 / kN","竖向分力 / kN","水平分力 / kN")]
    for s in load["slings"]:
        if s["force_t"] is None:
            rows.append((f"U{s['index']}",f"{s['x']:.3f} / {s['y']:.3f}",f"{s['length']:.3f}",
                         f"{s['angle_deg']:.2f}°","未平衡","—","—","—"))
            continue
        f,a = s["force_t"]*9.80665,math.radians(s["angle_deg"])
        rows.append((f"U{s['index']}",f"{s['x']:.3f} / {s['y']:.3f}",f"{s['length']:.3f}",
                     f"{s['angle_deg']:.2f}°",f"{f:.2f}",f"{s['equilibrium_min_kn']:.2f} ~ {s['equilibrium_max_kn']:.2f}",
                     f"{f*math.cos(a):.2f}",f"{f*math.sin(a):.2f}"))
    table(fig,96,rows,[24,54,33,43,50,58,53,53],step=45/len(rows))
    if beam.get("layout"):
        spec=beam["layout"]
        notes(fig,[f"1. {beam['label']}，吊梁总重 {beam['mass_t']:g} t，上下挂点高差 {spec['height_m']:g} m。",
                   "2. K 为下挂孔，索号对应见 S-02。上、下索独立连接。图示为索力方向，各索静力上限不能同时取值。",
                   "3. "+("水平姿态未平衡，索力不予列示。" if load.get("balance_issue") else "吊梁和连接件承载力及实际挂法需另核。")])
        clear_annotation_lines(fig)
        return fig
    notes(fig,[f"1. 吊梁质量 {beam['mass_t']:g} t，梁与吊物重心投影重合。上下吊点位于同一平面，梁轮廓为连接示意，尺寸 mm。",
               "2. B1～B4 对应下索 T1～T4，拉力详见 S-02。"+("上索与下索共用平面位置。" if len(upper)==4
                 else f"上吊点间距 {beam['upper_span_m']*1000:.0f} mm。")+"坐标原点为吊物形心。",
               "3. 图示为外力，分力列为名义值。梁体、吊耳、连接件及整体稳定性须另行校核。"])
    clear_annotation_lines(fig)
    return fig


def single_sheets(result):
    from dataclasses import replace
    from .figures import elevation_figure

    main = elevation_figure(result)
    builders = []
    if result.aux.get("case",{}).get("load"):
        builders.append(rigging)
        if result.aux["load"].get("spreader"):
            builders.append(beam_sheet)
    from functools import partial
    for record in result.aux.get("review",[]):
        if record["code"] == 4:
            builders.append(partial(review_sheet,record=record))
    count = len(builders) + int(main is not None)
    drawings = []
    if main:
        main.meta.update(kind="elevation",code="S-01")
        for i,item in enumerate(main.primitives):
            if isinstance(item,Text) and item.content=="1/1":
                main.primitives[i] = replace(item,content=f"1/{count}")
        drawings.append(main)
    for builder in builders:
        drawings.append(builder(result,(len(drawings)+1,count)))
    return drawings


def review_sheet(result,total,record):
    code = record["code"]
    setup = result.aux["case"]["review"]
    fig = page(result,code,record["title"],"review"+str(code),total)
    state = "有超限项" if record["issues"] else "初筛 · 适用条件待核"
    fig.add(Text(404,281,state,3.6,SLING if record["issues"] else BEAM,"right"))
    def rect(x,y,w,h,layer="OUTLINE"):
        fig.add(Polyline(((x,y),(x+w,y),(x+w,y+h),(x,y+h)),True,layer))

    s = setup["supports"]
    k = min(180/(s["span_x"]+s["pad_x"]),104/(s["span_y"]+s["pad_y"]))
    x,y = 160,188
    a,b = s["span_x"]*k/2,s["span_y"]*k/2
    w,h = s["pad_x"]*k,s["pad_y"]*k
    dim.dash_dot(fig,(x-a-8,y),(x+a+8,y))
    dim.dash_dot(fig,(x,y-b-8),(x,y+b+8))
    for i,(u,v) in enumerate(((-1,1),(1,1),(1,-1),(-1,-1)),1):
        cx,cy = x+u*a,y+v*b
        fig.add(Line(x,y,cx,cy,BEAM),Circle(cx,cy,1.1,SLING,True))
        rect(cx-w/2,cy-h/2,w,h)
        label(fig,(cx,cy+v*h/2),f"R{i}",SLING,(45,113,267,256))
    dim.h_dim(fig,x-a,x+a,116,f"{s['span_x']*1000:.0f}",ref_y=y-b,height=3)
    dim.v_dim(fig,y-b,y+b,48,f"{s['span_y']*1000:.0f}",ref_x=x-a,height=3)
    peak = max(s["reactions"])
    fig.add(Text(160,265,"支腿中心布置 · 车头向右 · 尺寸 mm",3.6,"TEXT","center"),
            Text(334,265,"单腿平均压力 · kPa",3.6,"TEXT","center"))
    span = 88/max(s["allowable"],peak/s["area"])
    for i,r in enumerate(s["reactions"]):
        z = 232-i*29
        q = r/s["area"]
        rect(295,z,q*span,7,SLING if q>s["allowable"] else FORCE)
        fig.add(Text(289,z+5,f"R{i+1}",3,"TEXT","right"),Text(295,z+14,f"{q:.2f}",3))
    x = 295+span*s["allowable"]
    dim.dashed(fig,(x,132),(x,250),layer=SLING)
    fig.add(Text(x,128,f"限值 {s['allowable']:g}",3,SLING,"center"))
    widths = [40,48,58,63,58,53,48]
    table(fig,96,[record["headers"],*record["rows"]],widths,step=min(13,45/(len(record["rows"])+1)))
    notes(fig,[f"{i}. {s}" for i,s in enumerate(record["notes"],1)])
    clear_annotation_lines(fig)
    return fig
