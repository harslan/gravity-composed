"""Exploratory paired replay, after the predeclared tolerance and holdout tests.

These reuse the 128 draws. They are neither fresh validation nor a search
for different layouts. Source poses and the installed cup stay frozen.
"""
from concurrent.futures import ProcessPoolExecutor
import argparse
import csv
import random
import numpy as np
from lock import E, L, check, digest, load, save
from holdout import draw, evaluate, N, SEED
from verify import csv_out

DEST=E/'mounting'
CASES=[
    ('translation_only',.1,0.),
    ('tilt_only',0.,.01),
    ('one_fifth',.02,.002),
    ('one_tenth',.01,.001)
]


def summarize(label, rows):
    passed=[r for r in rows if r['max_note_spread_ms']!='']
    values=np.array([float(r['max_note_spread_ms']) for r in passed])
    return dict(case=label,trials=len(rows),mm=float(rows[0]['mm']),deg=float(rows[0]['degrees']),
        individually_passed={k:sum(r[k]=='pass' for r in rows) for k in 'ABC'},
        all_pass=len(passed),within_1ms=int(np.sum(values<=1.)),
        joint_only_spread_ms=dict(zip(['min','median','p95','max'],
           np.quantile(values,[0,.5,.95,1]).tolist())) if len(values) else None)


def run(jobs):
    check()
    report=load(DEST/'holdout.json')
    assert {k:digest(L/(k+'.json')) for k in 'ABC'}==report['layout_hashes']
    assert SEED==report['seed']
    rng=random.Random(SEED)
    draws=[draw(rng) for _ in range(N)]
    with (DEST/'holdout.csv').open() as f:
        data=[r for r in csv.DictReader(f) if float(r['mm'])==.1]
    aggregate=[summarize('fine_holdout',data)]
    rows=[]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for name,mm,deg in CASES:
            jobspec=[(k+1,d,mm,deg) for k,d in enumerate(draws)]
            trial=list(pool.map(evaluate,jobspec,chunksize=4))
            aggregate.append(summarize(name,trial))
            print(aggregate[-1],flush=True)
            rows.extend([dict(condition=name,**r) for r in trial])
            csv_out(DEST/'sensitivity.csv',rows)
            save(DEST/'sensitivity.json',dict(seed=SEED,results=aggregate,
                 status='Exploratory. Reuses the same holdout errors with individual components zeroed or rescaled. '
                 'The cup is fixed. Conditional spread summaries include only trials with all three passing.'))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--jobs',type=int,default=3)
    run(p.parse_args().jobs)
