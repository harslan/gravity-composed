"""Forward shooting for static solids. Bearings and speeds are design variables ONLY."""
from dataclasses import dataclass
import math
import numpy as np
from lock import s,L,S,E,check,load,save,utc
from shapes import centers,align,compare
from functools import lru_cache

A = s.parse_machine(load(L/'A.json'))
DROP = -A.cup.floor[1]-s.R
PREF = np.array([s.preferred_speed(i) for i in range(25)])
ALPHA = [math.atan2(s.heading(i)[2],s.heading(i)[0]) for i in range(25)]
START = s.fly(A.release, s.O, s.LEAD)


def build(angles, speeds, twist=None):
    """Same serial aim/place/flight as the parent solver with a bearing per chord."""
    p,v = START
    bars = []
    for i,(angle,speed) in enumerate(zip(angles,speeds)):
        phase = float(angle)-ALPHA[i]
        n = s.aim(i, v, phase, float(speed)/s.preferred_speed(i))
        bar = s.place(i,p,n,phase)
        if twist is not None:
            from dataclasses import replace
            bar = replace(bar, along=s.rotate(bar.along,n,twist[i]), across=s.rotate(bar.across,n,twist[i]))
        bars.append(bar)
        p,v=s.fly(p,s.bounce(v,n),s.DUR[i])
    assert len(bars)==25
    return s.Machine(A.release,tuple(bars),s.catch_at(p,v))


def dimensions(m):
    """XYZ extents of all solids, initial sphere and cup."""
    bounds = []
    for b in m.bars:
        d = np.abs(np.asarray(b.axes)).T @ np.array(b.half)
        bounds += [b.center+d,b.center-d]
    c=m.cup
    bounds.extend([c.floor+np.array([c.outer,c.depth,c.outer]),
                   c.floor-np.array([c.outer,c.base,c.outer]),m.release+np.full(3,s.R),
                   m.release-np.full(3,s.R)])
    xyz=np.array(bounds)
    return np.ptp(xyz,axis=0)


def assess(m):
    a = s.simulate(m)
    rec=dict(stop=a.stop, order=[h.bar for h in a.hits], **s.observations(a),
             dimensions_m=dimensions(m).tolist(), cup_radius=m.cup.radius,
             design_drop_m=-m.cup.floor[1]-s.R)
    try:
        rec['pair_clearance_m']=s.check_layout(m)
        summary=s.inspect_run(m,a)
        rec.update(valid_primary=True,drop_m=summary['drop_height_m'],cup_clearance_m=summary['cup_clearance_m'])
    except s.Invalid as err:
        rec.update(valid_primary=False,error=str(err))
    return a,rec


def probes():
    check()
    candidates = {'B': [0,0,0,0,0,0,180,180,180,180,180,180,0,0,0,0,0,0,0,180,180,180,180,180,180],
                  'C': [0,52,104,156,208,260,312,364,416,468,520,572,614,656,695,701,707,713,719,725,765,805,845,885,925]}
    out = S/'first'
    rows={}
    for key,a in candidates.items():
        m=build(np.deg2rad(a),PREF)
        run,obs=assess(m)
        rows[key] = dict(bearings_deg=a,preferred_speeds=PREF.tolist(), **obs)
        if obs['valid_primary']:
            rows[key]['shape']=compare(centers(s.simulate(A)),centers(run))
        save(out/(key+'.json'),dict(**s.geometry(m),**s.run_data(run)))
        print(key,obs)
    save(out/'screen.json',dict(stage='unconstrained probes before height matching', candidates=rows))


if __name__=='__main__':
    probes()
