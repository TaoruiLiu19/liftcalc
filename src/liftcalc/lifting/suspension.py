"""Single-hook statics. Local axes are fixed to the load, global Z is vertical."""
import math

from liftcalc.core.errors import InputError

G = 9.80665


def equal_legs(shape, weight, clearance, length=None):
    """Rotate the rigid pyramid to align the CG-to-apex vector with global +Z."""
    from .load_geometry import lugs
    x, y, z = shape.cg_x, shape.cg_y, shape.cg_z
    a, b, half = shape.lug_x, shape.lug_y, shape.height / 2
    run = math.hypot(a, b)
    if length is not None and length <= run:
        raise InputError("统一索长必须大于吊点至顶面中心的水平距离")
    rise = math.sqrt(length**2-run**2) if length else shape.sling_height or math.sqrt(3)*run
    estimated = length is None and shape.sling_height is None
    length = math.hypot(run, rise)
    d = rise + half - z
    h = math.hypot(x, y, d)
    # Intersection of the gravity line with the pickup plane determines the
    # barycentric weights of the four concurrent tensile forces.
    fx, fy = x*rise/(a*d), y*rise/(b*d)
    if max(abs(fx), abs(fy)) >= 1:
        raise InputError("等长吊索无法形成四索均可受拉的静平衡，请复核重心及吊点")
    u, v, w = -x/h, -y/h, d/h

    def rotate(i, j, k):
        f = (u*i+v*j)/(1+w) + k
        return (i-u*f, j-v*f, u*i+v*j+w*k)

    apex = rotate(0, 0, half+rise)
    cg = rotate(x, y, z)
    corners = [rotate(i*shape.length/2, j*shape.width/2, k*half)
               for k in (-1, 1) for i, j in ((-1,-1),(1,-1),(1,1),(-1,1))]
    slings = []
    per_unit = weight*w*length/rise
    for pin in lugs(shape):
        p = rotate(pin.x, pin.y, pin.z)
        sx = (1+math.copysign(1,pin.x)*fx)/2
        sy = (1+math.copysign(1,pin.y)*fy)/2
        cos = (apex[2]-p[2])/length
        if cos <= 0:
            raise InputError("平衡姿态出现非上行吊索，请复核索长及重心")
        force = per_unit*sx*sy
        slings.append(dict(index=pin.index, name=pin.name, x=pin.x, y=pin.y, point=p, length=length,
                           run=math.dist(p[:2],apex[:2]), angle_deg=math.degrees(math.acos(min(1,cos))),
                           force_t=force, share=force*cos/weight,
                           equilibrium_min_kn=G*per_unit*max(0,sx+sy-1),
                           equilibrium_max_kn=G*per_unit*min(sx,sy)))
    forces = [s["force_t"] for s in slings]
    angles = [s["angle_deg"] for s in slings]
    included = 2*math.degrees(math.atan2(run,rise))
    floor = min(p[2] for p in corners)
    hook_height = clearance + apex[2]-floor
    return dict(pose=dict(corners=corners, apex=apex, cg=cg, tilt=math.degrees(math.atan2(math.hypot(x,y),d)),
                          dx=shape.length*u, dy=shape.width*v, floor=floor),
                slings=slings, max_force_t=max(forces), min_force_t=min(forces),
                max_angle_deg=max(angles), min_angle_deg=min(angles), hook_xy_m=list(apex[:2]),
                included_angle_deg=included, governing_pair=[1,4], angle_ok=included<=60+1e-9,
                sling_height_m=rise, sling_height_derived=estimated,
                required_lift_height_m=hook_height, hook_height_m=hook_height,
                notes=["四索等长、汇于一点，按刚性吊物自由悬吊静平衡计算，未计索具伸长及自重偏心。",
                       "各索静力范围单独求取，不能同时取上限。应试吊确认姿态、张紧状态及允许倾角。"])


def twin_upper(load, span, automatic):
    """Two symmetric upper eyes about the common CG, parallel to the long axis."""
    beam = load["spreader"]
    cx, cy = (load["cg"][k] for k in "xy")
    a = span/2
    if abs(cx)+a > load["length_m"]/2 or abs(cy)>load["width_m"]/2:
        raise InputError("上吊点超出吊物长宽投影，请复核梁上吊点间距及重心")
    rise = math.sqrt(3)*a if automatic else load["sling_height_m"]-beam["rise_m"]
    if rise<=0:
        raise InputError("吊钩须高于吊梁")
    angle = math.degrees(math.atan2(a, rise))
    length = math.hypot(a,rise)
    force = (load["weight_t"]+beam["mass_t"])*length/(2*rise)
    beam["upper_span_m"] = span
    load.update(slings=[dict(index=i, name=f"U{i}", x=cx+s*a, y=cy, run=a, length=length, angle_deg=angle,
                             share=.5, force_t=force, equilibrium_min_kn=force*G, equilibrium_max_kn=force*G)
                        for i,s in enumerate((-1,1),1)],
                min_force_t=force,max_force_t=force,min_angle_deg=angle,max_angle_deg=angle,
                included_angle_deg=angle*2,angle_ok=angle*2<=60+1e-9,governing_pair=[1,2],
                sling_height_m=beam["rise_m"]+rise)
    load["notes"] = ["两上吊点沿长向对称布置在组合重心两侧，梁与吊物重心竖向对齐。须核对实梁吊点与抗倾稳定性。",
                     *[n for n in load["notes"] if "侧吊" in n]]
    load["required_lift_height_m"] = load["clearance_m"]+load["height_m"]+load["sling_height_m"]
    load["hook_height_m"] = load["required_lift_height_m"]


def geometry(load):
    """All views use the same transformed corners, pickup points and hook."""
    pose, beam = load.get("pose"), load.get("spreader")
    if pose:
        pins = [s["point"] for s in load["slings"]]
        return pose["corners"], pins, pins, pose["apex"], pose["cg"]
    a,b,c = [load[k+"_m"]/2 for k in ("length","width","height")]
    cg = tuple(load["cg"][k] for k in "xyz")
    corners = [(x,y,z) for z in (-c,c) for x,y in ((-a,-b),(a,-b),(a,b),(-a,b))]
    upper = [(s["x"],s["y"],c+(beam["rise_m"] if beam else 0)) for s in load["slings"]]
    pins = [(s["x"],s["y"],s["z"]) for s in beam["lower"]] if beam else upper
    return corners,pins,upper,(*cg[:2],c+load["sling_height_m"]),cg
