"""One physical bar-roll choice, based on uncertainty and flight clearance."""
from dataclasses import replace
import shutil
import argparse
import numpy as np
from lock import s,S,L,E,load,save,check,digest
from design import A,assess
from shapes import compare,align,centers
from axes import orient
from clearance import study,trace,by_bar


def select(folder,output):
    check()
    requests=load(folder/'checkpoint.json')['requests']
    pts={'A':centers(s.simulate(A))}
    chosen={}
    for key in 'BC':
        m=s.parse_machine(load(folder/(key+'.json')))
        estimated,rows=orient(m)
        run,t,p=trace(m)
        gaps=by_bar(estimated,run,t,p)
        selected=[]
        # The unrotated early bars already have substantial width margin.
        # Only rotate when predicted one-sigma width error exceeds a quarter
        # of the usable half-width. Preserve >= 75 mm of return clearance.
        for b,alt,st,g in zip(m.bars,estimated.bars,rows,gaps):
            use=(st['initial_width_sigma_mm']>1000*b.width/8 and g['lower_bound_m']>.075)
            selected.append(alt if use else b)
            st['adopted_roll_rad']=st['twist_rad'] if use else 0.
            st['proposed_gap_bound_m']=g['lower_bound_m']
        final=replace(m,bars=tuple(selected))
        run2,stats=s.verify(final)
        before=s.compare_runs(run,run2)
        sol=s.solution_data(final,run2,stats)
        s.check_claims(sol,final,run2,stats)
        bound=study(final)
        assert bound['minimum']['lower_bound_m']>.075
        save(output/(key+'.json'),sol)
        save(output/(key+'-clearance.json'),bound)
        save(output/(key+'-axes.json'),dict(before_after=before,changes=rows))
        pts[key]=centers(run2)
        requests[key]['twist_rad']=[r['adopted_roll_rad'] for r in rows]
        chosen[key]=[r['bar'] for r in rows if r['adopted_roll_rad']]
        print(key,chosen[key],bound['minimum'],before,flush=True)
    diff=[align(pts[a],pts[b])['normalized_rms'] for a,b in ('AB','AC','BC')]
    save(output/'checkpoint.json',dict(verified=True,requests=requests,changed_axes=chosen,
            residuals=diff,least=min(diff),input=folder.name))


def promote(folder):
    check()
    assert load(folder/'checkpoint.json')['verified']
    for k in 'BC':
        source=folder/(k+'.json')
        s.verify_solution(s.read_json(source))
        shutil.copyfile(source,L/source.name)
    save(L/'selection.json',dict(checkpoint=str(folder.relative_to(S.parent)),**load(folder/'checkpoint.json')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source',default='maximum')
    p.add_argument('--dest',default='guarded')
    p.add_argument('--promote',action='store_true')
    opts=p.parse_args()
    if opts.promote:
        promote(S/opts.dest)
    else:
        select(S/opts.source,S/opts.dest)
