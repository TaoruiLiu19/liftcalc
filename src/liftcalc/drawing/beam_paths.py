"""Shared geometry for plan, elevations and axonometric drawings."""
import math

from .primitives import Circle, Line, Polyline


def paths(beam):
    for index,bar in enumerate(beam["bars"]):
        if beam["layout"]["kind"] == "frame":
            yield bar
            yield [(x,y,beam["joins"][0][2]) for x,y,_ in bar]
            for x,y,z in bar[:-1]:
                yield [(x,y,z),(x,y,beam["joins"][0][2])]
            for x,y,z in beam["joins"]:
                v=min(bar,key=lambda q: math.dist((x,y),q[:2]))
                yield [(x,y,z),(v[0],v[1],z)]
                yield [(x,y,z+beam["layout"]["height_m"]),v]
            continue
        a,b=bar
        h=beam["layout"]["height_m"]
        w=beam["layout"]["width_m"]
        dx,dy=(0,w/2) if beam["layout"]["direction"]=="x" else (w/2,0)
        ta,tb=beam.get("top_bars",beam["bars"])[index]
        for s in (-1,1):
            u,v=[(x+s*dx,y+s*dy,z) for x,y,z in (a,b)]
            top=[(x+s*dx,y+s*dy,z) for x,y,z in (ta,tb)]
            yield [*top,(*v[:2],v[2]-h),(*u[:2],u[2]-h),top[0]]
        for border,delta in ((bar,-h),((ta,tb),0)):
            for x,y,z in border:
                yield [(x-dx,y-dy,z+delta),(x+dx,y+dy,z+delta)]


def draw_body(fig,beam,view):
    for path in paths(beam):
        for a,b in zip(path,path[1:]):
            u,v=view(a),view(b)
            if math.dist(u,v)>.01:
                fig.add(Line(*u,*v,"TRACE_CENTER"))
    for p in set(map(tuple,beam["joins"])):
        fig.add(Circle(*view(p),.72,"RIGGING",filled=True))


def draw_bands(fig,beam,view):
    for band in beam.get("bands",[]):
        pts = []
        for p in band["path"]:
            v=view(p)
            if not pts or math.dist(v,pts[-1])>.01:
                pts.append(v)
        if len(pts)>1:
            fig.add(Polyline(tuple(pts),False,"RIGGING"))
