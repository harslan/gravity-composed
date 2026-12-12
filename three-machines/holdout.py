"""A second set of matched, uncorrected mounting trials after design selection."""
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor
import argparse
import math
import random
from collections import Counter
import numpy as np
from lock import s, L, E, load, save, check, digest
from verify import csv_out

SEED=20261212
N=128


def draw(rng):
    return [rng.uniform(-1.,1.) for _ in range(3+5*25)]


def model(m,values,mm,tilt):
    it=iter(values)
    def perturb(v):
        return s.add(v,tuple(.001*mm*next(it) for _ in range(3)))
    def skew(b):
        a,c=(math.radians(tilt*next(it)) for _ in range(2))
        def turn(v):
            return s.rotate(s.rotate(v,b.along,a),b.across,c)
        return replace(b,center=perturb(b.center),along=turn(b.along),across=turn(b.across),normal=turn(b.normal))
    return s.Machine(perturb(m.release),tuple(skew(b) for b in m.bars),m.cup)


def evaluate(task):
    i,values,mm,deg=task
    results=[]
    strikes=[]
    row=dict(trial=i,mm=mm,degrees=deg)
    for k in 'ABC':
        m=model(s.parse_machine(load(L/(k+'.json'))),values,mm,deg)
        try:
            trial=s.simulate(m)
            s.check_layout(m)
            s.inspect_run(m,trial)
            result='pass'
            strikes.append([h.t for h in trial.hits[:25]])
        except s.Invalid as e:
            result=str(e)
        results.append(result)
        row[k]=result
    row['joint_success']=all(r=='pass' for r in results)
    row['max_note_spread_ms']=np.ptp(np.array(strikes),0).max()*1000 if len(strikes)==3 else ''
    return row


def experiment(jobs=4):
    protocol=check()
    initial={k:digest(L/(k+'.json')) for k in 'ABC'}
    rng=random.Random(SEED)
    draws=[draw(rng) for _ in range(N)]
    tasks=[(i+1,d,mm,deg) for mm,deg in protocol['robustness']['xyz_mm_and_local_tilts_degrees'] for i,d in enumerate(draws)]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        rows=list(pool.map(evaluate,tasks,chunksize=3))
    assert initial=={k:digest(L/(k+'.json')) for k in 'ABC'}
    csv_out(E/'mounting/holdout.csv',rows)
    stats=[]
    for mm,deg in protocol['robustness']['xyz_mm_and_local_tilts_degrees']:
        selected=[r for r in rows if r['mm']==mm]
        all_ok=[r for r in selected if r['joint_success']]
        stats.append(dict(mm=mm,deg=deg,trials=N,passed={k:sum(r[k]=='pass' for r in selected) for k in 'ABC'},
                     all_pass=len(all_ok),all_pass_within_1ms=sum(bool(r['max_note_spread_ms']<=1.) for r in all_ok)))
    print(stats)
    save(E/'mounting/holdout.json',dict(seed=SEED,layout_hashes=initial,results=stats,
        method='Uniform matched XYZ release and bar center errors, plus two local tilts per bar. The same normalized draws were scaled at both levels. Cup fixed and no re-solving.'))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--jobs',type=int,default=4)
    E.joinpath('mounting').mkdir(exist_ok=True)
    experiment(parser.parse_args().jobs)
