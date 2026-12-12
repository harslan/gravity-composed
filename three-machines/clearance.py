"""Measure nearby passes, including returns to a previously struck solid."""
from pathlib import Path
from dataclasses import replace
import numpy as np
from lock import s, L, S, E, load, save, utc, check

WINDOW=.075


def trace(m):
    samples=[]
    run=s.simulate(m,on_sample=lambda t,p:samples.append((t,*p)))
    s.inspect_run(m,run)
    a=np.array(samples)
    assert np.diff(a[:,0]).max() < s.DT+1e-12
    return run,a[:,0],a[:,1:]


def distance_series(b,p):
    q=np.abs((p-b.center)@np.asarray(b.axes).T)-b.half
    return np.linalg.norm(np.maximum(0.,q),axis=1)-s.R


def by_bar(m,run,t,p):
    # A distance function to any solid is 1-Lipschitz. Include .5dt of
    # samples inside the excluded time window to cover its boundaries.
    # With a closed energy budget, speed <= sqrt(2*g*drop to the lowest
    # sampled point) + one step of g, even between samples.
    vmax=np.sqrt(2*s.G*(m.release[1]-min(p[:,1])))+s.G*s.DT
    error=vmax*s.DT*.5+1e-9
    rows=[]
    for b,h in zip(m.bars,run.hits):
        d=distance_series(b,p)
        d[np.abs(t-h.t)<WINDOW-s.DT*.5]=np.inf
        k=np.argmin(d)
        rows.append(dict(bar=b.id,t_s=float(t[k]),since_strike_s=float(t[k]-h.t),
            sampled_gap_m=float(d[k]),lower_bound_m=float(d[k]-error)))
    return rows


def study(m):
    r,t,p=trace(m)
    rows=by_bar(m,r,t,p)
    return dict(excluded_s_each_side_of_own_contact=WINDOW,
                minimum=min(rows,key=lambda b:b['sampled_gap_m']),by_bar=rows)


if __name__=='__main__':
    import sys
    check()
    for folder in sys.argv[1:]:
        for key in ('ABC' if folder=='layouts' else 'BC'):
            m=s.parse_machine(load(Path(folder)/(key+'.json')))
            rows=study(m)
            print(folder,key,rows['minimum'],flush=True)
            save((E if folder=='layouts' else Path(folder))/(key+'-clearance.json'),rows)
