"""Screen expanded modules in one coordinate system before a visual review.

Metres, bottom z, one-based indices in each module. Inner solids are for
penetration tests. Outer dimensions are only used to allow plausible contact.
An empty result does not certify mesh clearance or structural stability.
"""
from dataclasses import dataclass
import math


_OPEN = {"rack", "platform", "gantry", "frame"}
_DECOR = {"trees", "road"}
_ROUND = {"tank", "barrel", "column", "tower", "stack", "cooler"}
_GROUND = .06
_NEAR = .45
_LIMIT = 12


@dataclass(frozen=True)
class _Body:
    """Horizontal rectangle or disk, extruded between lo and hi."""
    x: float
    y: float
    a: float
    b: float
    lo: float
    hi: float
    radius: float = 0.

    def gap(self, other):
        radius = self.radius + other.radius
        dx = abs(self.x-other.x) - self.a - other.a + radius
        dy = abs(self.y-other.y) - self.b - other.b + radius
        if not radius:
            return max(dx, dy)
        return math.hypot(max(0.,dx), max(0.,dy)) + min(0.,max(dx,dy)) - radius


class _Part:
    def __init__(self, module, index, item):
        self.tag = f"{module} #{index}"
        self.kind = k = item["kind"]
        x,y,z,w,d,h,yaw = (item[key] for key in ("x","y","z","w","d","h","yaw"))
        if (not all(type(n) in (float,int) and math.isfinite(n) for n in (x,y,z,w,d,h,yaw))
                or min(w,d,h) <= 0 or z < 0 or yaw % 90):
            raise ValueError("invalid dimensions")
        # Same axis convention as scene_renderer revision 2.
        horizontal = k=="pipe" or (k=="barrel" and max(w,d)>=max(h,1.2*min(w,d)))
        if yaw % 180:
            w,d = d,w
        upright = k in _ROUND and not horizontal
        if upright:
            w=d=min(w,d)
        a,b = w/2,d/2
        self.outer = _Body(x,y,a,b,z,z+h,a if upright else 0.)
        self.axis_x = w>=d
        self.key = (k,*(round(n,6) for n in (x,y,z,w,d,h)),yaw%180 if k in _OPEN else 0)
        self.core = None
        if k in _OPEN or k in _DECOR:
            return
        if horizontal:
            diameter = min(w,d,h)
            center = z+h-diameter/2
            # Inscribed square in the circular bore, no collars or piers.
            r = .27*diameter
            length = max(a,b)-(.24*diameter if k=="barrel" else 0)
            u,v = (length,r) if self.axis_x else (r,length)
            self.core = _Body(x,y,u,v,center-r,center+r)
        elif upright:
            fraction = {"stack":.26,"cooler":.28,"tank":.42,"barrel":.42}.get(k,.375)
            r = fraction*w
            self.core = _Body(x,y,r,r,z,z+h*(.87 if k in {"tank","barrel"} else .94),r)
        elif k=="sphere":
            # Cylinder inside the ellipsoid, excluding the empty corners and poles.
            r = min(w,d)*.38
            self.core = _Body(x,y,r,r,z+.2*h,z+.8*h,r)
        elif k in {"box","shed"}:
            self.core = _Body(x,y,a*.96,b*.96,z,z+h*(.78 if k=="shed" else .92))
        else:
            raise ValueError("unknown kind")


def _penetrates(left, right):
    a,b = left.core,right.core
    if not a or not b or min(a.hi,b.hi)-max(a.lo,b.lo)<=.035 or a.gap(b)>=-.035:
        return False
    if left.kind=="pipe" or right.kind=="pipe":
        if left.kind==right.kind:
            return False  # elbows, tees and common headers need a visual check
        pipe = left if left.kind=="pipe" else right
        p,q = (a,b) if pipe is left else (b,a)
        # An end entering a vessel can be an intentional nozzle. Report a
        # through-crossing only when both ends extend beyond the other body.
        return (p.a>abs(p.x-q.x)+q.a+.05 if pipe.axis_x else p.b>abs(p.y-q.y)+q.b+.05)
    return True


def _supports(base, child):
    p,q = base.outer,child.outer
    if base.kind in {"pipe","trees","sphere"} or p.lo>=q.lo or p.hi<q.lo-.08:
        return False
    levels = (1.,)
    if base.kind in _OPEN:
        # The handrail is higher than the load-bearing deck.
        levels = (1.,.905,.725,.485,.245) if base.kind=="rack" else (1.,.905)
    for level in levels:
        delta = p.lo+(p.hi-p.lo)*level-q.lo
        if delta<-.08 or delta>max(.12,.06*(q.hi-q.lo)):
            continue
        footprint = q
        if child.kind=="sphere":
            # At the bottom pole only the centre can carry the sphere.
            t = min(.5,(max(0.,delta)+.08)/(q.hi-q.lo))
            scale = 2*math.sqrt(t*(1-t))
            footprint = _Body(q.x,q.y,q.a*scale,q.b*scale,q.lo,q.hi)
        if (base.kind=="frame" and abs(p.x-q.x)+footprint.a<p.a*.82
                and abs(p.y-q.y)+footprint.b<p.b*.82):
            continue  # open centre, no slab
        if p.gap(footprint)<=.025:
            return True
    return False


def _near_pipe(left,right):
    a = left.core if left.kind=="pipe" else left.outer
    b = right.core if right.kind=="pipe" else right.outer
    if max(a.gap(b),a.lo-b.hi,b.lo-a.hi)<=_NEAR:
        return True
    # A pipe's integral stands extend down to its specified base, even
    # when the actual pipe is several metres above the supporting deck.
    return (_supports(left,right) if left.kind!="pipe" else
            _supports(right,left) if right.kind!="pipe" else False)


def inspect_modules(modules):
    """Return up to twelve actionable findings across all parts of one object."""
    issues, seen, parts = [], {}, []
    for name in sorted(modules):
        for index,item in enumerate(modules[name],1):
            try:
                part = _Part(name,index,item)
            except (TypeError,KeyError,ValueError,OverflowError):
                issues.append(f"{name} #{index} — проверь тип, размеры и поворот")
            else:
                if part.key in seen:
                    issues.append(f"{part.tag} — дубль {seen[part.key]}")
                else:
                    seen[part.key]=part.tag
                    parts.append(part)
            if len(issues)>=_LIMIT:
                return issues

    # Sweep on X. A ground path can cross module boundaries and does not
    # depend on whether a designer listed the supported object first.
    supports = {p:[] for p in parts}
    pipes = {p:[] for p in parts if p.kind=="pipe"}
    active=[]
    for p in sorted(parts,key=lambda t:t.outer.x-t.outer.a):
        a=p.outer
        active=[q for q in active if q.outer.x+q.outer.a+_NEAR>=a.x-a.a]
        for q in active:
            b=q.outer
            if abs(a.y-b.y)>a.b+b.b+_NEAR or a.lo>b.hi+_NEAR or b.lo>a.hi+_NEAR:
                continue
            if _penetrates(p,q):
                issues.append(f"{p.tag} — проверь пересечение {p.kind} с {q.tag} ({q.kind})")
                if len(issues)>=_LIMIT:
                    return issues
            if p in pipes or q in pipes:
                if _near_pipe(p,q):
                    if p in pipes and q.kind not in _DECOR:
                        pipes[p].append(q)
                    if q in pipes and p.kind not in _DECOR:
                        pipes[q].append(p)
            else:
                base,child=(p,q) if a.lo<b.lo else (q,p)
                if _supports(base,child):
                    supports[child].append(base)
        active.append(p)

    grounded=set()
    for p in sorted(parts,key=lambda t:t.outer.lo):
        if p.outer.lo<=_GROUND or any(q in grounded for q in supports[p]):
            grounded.add(p)
        elif p.kind not in _DECOR and p not in pipes:
            reason="нет непрерывной опоры до земли" if supports[p] else "нет опоры под основанием"
            issues.append(f"{p.tag} — {p.kind}, {reason}")
            if len(issues)>=_LIMIT:
                return issues

    # Check whole runs, not individual spans: a middle pipe may touch only pipes.
    visited=set()
    for start in pipes:
        if start in visited:
            continue
        pending=[start]
        attached=anchored=False
        while pending:
            p=pending.pop()
            if p in visited:
                continue
            visited.add(p)
            anchored |= p in grounded
            for q in pipes[p]:
                if q in pipes:
                    pending.append(q)
                else:
                    attached=True
                    anchored |= q in grounded
        if not attached or not anchored:
            reason="оторван от оборудования и опор" if not attached else "нет пути к земле через опоры"
            issues.append(f"{start.tag} — участок труб {reason}")
            if len(issues)>=_LIMIT:
                break
    return issues
