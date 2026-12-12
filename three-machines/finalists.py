"""Promote preferences to static solids and replay them at both resolutions.

The parent verify() also launches an independent Decimal trajectory. Checkpoints
in search/ are kept separate from the three exported instruments.
"""
import argparse
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from math import hypot
import numpy as np
from design import s, A, S, DROP, check, load, save, build, assess, utc
from propose import ADJUST
from shapes import centers, align, angles


def exact(a,h,twist=None):
    # Correct a *geometry request* in the one predeclared search direction.
    # Never change the release, the collision impulse or a simulated velocity.
    f,derivative=0.,1.9
    history=[]
    for _ in range(9):
        m=build(a,h+f*ADJUST,twist)
        err=-m.cup.floor[1]-s.R-DROP
        history.append([float(f),err])
        if abs(err)<5e-12:
            return m,history
        if len(history)>1:
            delta=f-history[-2][0]
            derivative=(err-history[-2][1])/delta
        if abs(derivative)<.01:
            break
        f-=err/derivative
    raise s.Infeasible('Drop solve stalled')


def trial(request):
    a,h,twist=(request[k] for k in ('bearings_rad','speed_request_m_s','twist_rad')) if 'twist_rad' in request else (
           request['bearings_rad'],request['speed_request_m_s'],None)
    try:
        m,history=exact(np.array(a),np.array(h),twist)
        run,record=assess(m)
        proxy=request['proxy']
        record.update(index=request['index'],height_iterations=history,proxy=proxy)
        if not record['valid_primary']:
            return record,None,None
        if (m.cup.radius!=A.cup.radius or record['pair_clearance_m']<.07
            or record['cup_clearance_m']<.07 or max(record['dimensions_m'][::2])>4.1):
            record['deselected']='Clearance or envelope preference'
            return record,None,None
        return record,m,centers(run)
    except (s.Infeasible,s.Invalid) as exc:
        return dict(index=request['index'],valid_primary=False,error=str(exc)),None,None


def evaluate(folder,top,jobs):
    check()
    nominal=centers(s.simulate(A))
    archive={k:load(folder/(k+'-proposals.json'))[:top] for k in 'BC'}
    print('Primary trials',len(archive['B'])+len(archive['C']),utc(),flush=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        trials={k:list(pool.map(trial,archive[k])) for k in 'BC'}
    results={}
    for key,items in trials.items():
        for rec,m,x in items:
            if m:
                rec['residual_to_A']=align(nominal,x)['normalized_rms']
        results[key]=[rec for rec,_,_ in items]
        print(key,sum(bool(m) for _,m,_ in items),'retained of',len(items),flush=True)
    save(folder/'primary.json',results)
    candidates=[]
    for i,j in product(*(range(len(trials[k])) for k in 'BC')):
        b,mb,xb=trials['B'][i]
        c,mc,xc=trials['C'][j]
        if mb is None or mc is None:
            continue
        d=[b['residual_to_A'],c['residual_to_A'],align(xb,xc)['normalized_rms']]
        # Maintain a frontier for the secondary sensitivity objective.
        def penalty(entry):
            st=entry['proxy']
            return max(st[6]/23.13,st[7]/2.83,st[8]/2.45)
        sensitivity=max(penalty(b),penalty(c))
        candidates.append(dict(b=i,c=j,residuals=d,least=min(d),worst_proxy=sensitivity,
                               merit=min(d)-.061*max(0,sensitivity-.81)))
    if not candidates:
        raise RuntimeError('No pair ready for independent checks')
    ranked=sorted(candidates,key=lambda z:-z['merit'])
    save(folder/'pairs.json',dict(evaluated=len(candidates),best_distance=max(candidates,key=lambda z:z['least']),
                                best_merit=ranked[:10]))
    rejected=[]
    for pair in ranked:
        picked={}
        requests={}
        for k in 'BC':
            id_=pair[k.lower()]
            r,m,x=trials[k][id_]
            try:
                run,report=s.verify(m)
                solution=s.solution_data(m,run,report)
                s.check_claims(solution,m,run,report)
                picked[k]=solution
                requests[k]=archive[k][id_]
            except s.Invalid as err:
                rejected.append(dict(machine=k,index=r['index'],reason=str(err)))
                break
        if len(picked)==2:
            for k,sol in picked.items():
                save(folder/(k+'.json'),sol)
            save(folder/'checkpoint.json',dict(**pair,verified=True,requests=requests,rejected=rejected))
            print('Independent pass',folder.name,pair,utc(),flush=True)
            return
    raise s.Infeasible('No joint independent pass')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',default='paired')
    p.add_argument('--top',type=int,default=20)
    p.add_argument('--jobs',type=int,default=4)
    options=p.parse_args()
    evaluate(S/options.run, options.top,options.jobs)
