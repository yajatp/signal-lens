"""Generate a portable study atlas using the same link budget as live predictions.

All geometry is fictional. A local xy plane keeps the demonstration independent
of location permissions, network boundaries, provider keys, and precision GPS.
"""
import json
from functools import lru_cache
from math import ceil, exp, hypot, isfinite
from pathlib import Path

from app.physics.budget import evaluate_link

_CONFIG = Path(__file__).with_name("meridian.json")


def _inside(x, y, b):
    return b["min_x_m"] <= x <= b["max_x_m"] and b["min_y_m"] <= y <= b["max_y_m"]


def _elevation(x, y, s):
    if _inside(x, y, s["missing_terrain_bounds"]):
        return None
    h = s["ridge"]
    return 7 + 0.008*x + 0.003*y + h["relief_m"] * exp(
        -((x-h["cx_m"])/h["x_scale_m"])**2 - ((y-h["cy_m"])/h["y_scale_m"])**2)


@lru_cache(maxsize=1)
def scenario():
    s = json.loads(_CONFIG.read_text(encoding="utf-8"))
    buildings = []
    for id_, name, x0, y0, x1, y1, h in s["buildings"]:
        buildings.append(dict(id=id_, name=name, height_m=h,
            ground_m=round(_elevation((x0+x1)/2, (y0+y1)/2, s), 3),
            footprint=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]))
    s["buildings"] = buildings
    for t in s["towers"]:
        t["ground_m"] = round(_elevation(t["x_m"], t["y_m"], s), 3)
    for p in s["landmarks"]:
        p["sample_id"] = _grid_id(p["x_m"], p["y_m"])
    return s


def _grid_id(x, y):
    return f"g-{x}-{y}"


def _clipped_interval(x, y, dx, dy, bounds):
    """Strict interior of a rectangle along a segment, excluding tangent paths."""
    lo, hi = 0., 1.
    for start, d, low, high in ((x, dx, bounds[0], bounds[2]), (y, dy, bounds[1], bounds[3])):
        if abs(d) < 1e-12:
            if not low < start < high:
                return None
        else:
            a, b = (low-start)/d, (high-start)/d
            lo, hi = max(lo, min(a,b)), min(hi,max(a,b))
    return (lo,hi) if hi-lo > 1e-9 else None


def prediction(x, y, *, sample_id="pin", kind="point"):
    """Evaluate a synthetic point at exact coordinates, returning JSON-compatible data."""
    s = scenario()
    if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v) for v in (x,y)) or not _inside(x,y,s["bounds"]):
        raise ValueError("Point must have finite coordinates inside Meridian Ward [0,720] × [0,560] m.")
    a, t = s["assumptions"], s["towers"][0]
    dx,dy=t["x_m"]-x,t["y_m"]-y
    d=hypot(dx,dy)
    base=_elevation(x,y,s)
    rx=None if base is None else base + a["receiver_height_m"]
    tx=t["ground_m"]+t["height_m"]
    ray=lambda f: None if rx is None else rx+(tx-rx)*f
    n=max(1,ceil(d/a["profile_spacing_m"]))
    cuts={i/n for i in range(n+1)}
    intervals=[]
    indoor=False
    for b in s["buildings"]:
        (x0,y0),_,(x1,y1),_ = b["footprint"]
        if x0 < x < x1 and y0 < y < y1:
            indoor=True
        seg=_clipped_interval(x,y,dx,dy,(x0,y0,x1,y1))
        if seg is None:
            continue
        lo,hi=seg
        roof=b["ground_m"]+b["height_m"]
        intervals.append((lo,hi,b["id"],roof))
        cuts.update((lo,(lo+hi)/2,hi))
    miss=s["missing_terrain_bounds"]
    missing_interval=_clipped_interval(x,y,dx,dy,tuple(miss[k] for k in ("min_x_m","min_y_m","max_x_m","max_y_m")))
    if missing_interval:
        cuts.add(sum(missing_interval)/2)
    profile=[]
    intrusion=0.
    known = True
    for f in sorted(cuts):
        ground=_elevation(x+f*dx,y+f*dy,s)
        roof=max((h for l,r,_,h in intervals if l-1e-9<=f<=r+1e-9),default=None)
        line=ray(f)
        if ground is None or line is None:
            known=False
        else:
            intrusion=max(intrusion,ground-line)
        profile.append(dict(distance_m=round(f*d,2),ground_m=None if ground is None else round(ground,2),
            ray_m=None if line is None else round(line,2),roof_m=None if roof is None else round(roof,2)))
    ids=[] if rx is None else [bid for l,r,bid,h in sorted(intervals) if min(ray(l),ray(r))<h]
    params={k:a[k] for k in ("frequency_mhz","exponent","eirp_dbm","reference_m","loss_per_building_db","cap_db")}
    budget=evaluate_link(d,len(ids),intrusion if known else None,**params)
    # Keep unknown apart from measured zero. A missing receiver elevation means
    # we cannot determine even which roofs interrupt the ray.
    count = len(ids) if rx is not None else None
    if rx is None:
        budget["obstruction_penalty_db"] = None
    detail = None
    if indoor:
        detail = "Indoor reception is outside this outdoor model."
        budget.update(status="indoor_unmodeled", predicted_dbm=None,
                      sensitivity_low_dbm=None, sensitivity_high_dbm=None)
    elif d < 1.0:
        detail = "Receiver coincides with the transmitter in plan; near-field power is not modeled."
        budget.update(status="at_transmitter", baseline_dbm=None, distance_loss_db=None,
                      predicted_dbm=None, sensitivity_low_dbm=None, sensitivity_high_dbm=None)
    elif not known:
        detail = "The terrain profile is incomplete; the total cannot be computed."
    return dict(id=sample_id,kind=kind,x_m=round(x,3),y_m=round(y,3),
        ground_m=None if base is None else round(base,2),receiver_height_m=a["receiver_height_m"],
        tower_id=t["id"],tower_distance_m=round(d,2),obstruction_count=count,
        detail_note=detail,obstruction_ids=ids,profile=profile,max_intrusion_m=round(intrusion,2) if known else None,**budget)


def _sample_route(route, threshold, spacing):
    """Midpoint quadrature: each modeled point represents its local subsegment only."""
    samples=[]
    cum=weak=unknown=0.
    for (x0,y0),(x1,y1) in zip(route["points"], route["points"][1:]):
        length=hypot(x1-x0,y1-y0)
        if length==0:
            continue
        n=ceil(length/spacing)
        step=length/n
        for i in range(n):
            f=(i+0.5)/n
            p=prediction(x0+f*(x1-x0),y0+f*(y1-y0),sample_id=f"{route['id']}-{len(samples):02d}",kind="route")
            p.update(segment_length_m=round(step,3),along_m=round(cum+step*(i+.5),3))
            if p["predicted_dbm"] is None:
                unknown+=step
            elif p["predicted_dbm"] < threshold:
                weak+=step
            samples.append(p)
        cum+=length
    known=cum-unknown
    worst=min((p for p in samples if p["predicted_dbm"] is not None),key=lambda p:p["predicted_dbm"],default=None)
    summary=dict(length_m=round(cum,2),modeled_m=round(known,2),unknown_m=round(unknown,2),
        weak_m=round(weak,2),weak_pct=round(100*weak/known,2) if known>0 else None,
        threshold_dbm=threshold,worst_dbm=worst["predicted_dbm"] if worst else None,
        worst_sample_id=worst["id"] if worst else None)
    return dict(**route,sample_ids=[p["id"] for p in samples],summary=summary),samples


def build_atlas():
    s=scenario()
    step=s["grid_spacing_m"]
    bounds=s["bounds"]
    samples=[prediction(x,y,sample_id=_grid_id(x,y),kind="grid")
          for y in range(bounds["min_y_m"],bounds["max_y_m"]+1,step)
          for x in range(bounds["min_x_m"],bounds["max_x_m"]+1,step)]
    routes=[]
    for route in s["routes"]:
        r,rr=_sample_route(route,s["assumptions"]["threshold_dbm"],s["assumptions"]["route_spacing_m"])
        samples.extend(rr)
        routes.append(r)
    return dict(schema_version=1,scenario={k:v for k,v in s.items() if k!="routes"},samples=samples,routes=routes)
