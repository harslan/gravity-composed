"""Independent, solid-only reconstruction and cross-instrument measurements."""
from pathlib import Path
from itertools import combinations
from math import log2, dist, sqrt
from concurrent.futures import ProcessPoolExecutor
import argparse
import csv
import numpy as np
from lock import s,HERE,E,L,S,check,digest,load,save
from shapes import align,angles,compare,centers,control
from design import dimensions
from clearance import study


def csv_out(path,rows):
    with path.open('w', newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def solids(payload,protocol):
    # The dynamical input has no event, catch history or score field.
    m=s.parse_machine({key:payload[key] for key in ('initial_state','bars','cup')})
    for k in ('physics','marble','score','initial_state'):
        s.same_data(payload[k],protocol[k],k)
    cup=protocol['identical_cup']
    s.same_data({k:payload['cup'][k] for k in cup},cup)
    for declared,bar in zip(protocol['identical_stock'],payload['bars'],strict=True):
        s.same_data({k:bar[k] for k in declared},declared)
    s.check_layout(m)
    return m


def independent_score(m,r):
    """Geometrically identify pitch and face. Grade only after replay."""
    s.require(r.stop=='settled' and r.catch is not None, 'No retention')
    s.require(len(r.hits)==26,'Unexpected impact count')
    ids=[]
    midi=[]
    for h in r.hits[:-1]:
        s.require(1<=h.bar<=25 and h.feature=='playing_face','Wrong side or stray')
        b=m.bars[h.bar-1]
        ids.append(b.id)
        hz=s.PITCH_FACTOR/b.length**2
        note=69+12*log2(hz/440)
        s.require(abs(note-round(note))<1e-10, 'Pitch outside scale')
        midi.append(round(note))
        v=s.sub(h.point,b.face)
        s.require(abs(s.dot(v,b.normal))<3e-10 and abs(s.dot(v,b.along))<b.length/2
                  and abs(s.dot(v,b.across))<b.width/2 and dist(h.n,b.normal)<2e-12, 'Face mismatch')
    s.require(tuple(midi)==s.MIDI and ids==list(range(1,26)), 'Sequence failed')
    c=r.catch
    h=r.hits[-1]
    s.require(h.bar==0 and h.feature=='pad' and r.hits[-2].t<c.entry_t<h.t<c.rest_t, 'Catch order')
    s.require(c.clearance>0 and all(s.radial(p,m.cup)+s.R<m.cup.radius for p in (c.entry,h.p,c.rest))
             and dist(c.rest,r.end_p)<1e-11 and abs(c.rest[1]-m.cup.floor[1]-s.R)<1e-11,'Retention')
    s.require(s.observations(r)['failure_cause'] is None, 'Replay timing')
    return dict(ids=ids,midi_from_length=midi,faces=25,unintended=0,retained=True)


def audit(path):
    protocol=check()
    data=s.read_json(path)
    m=solids(data,protocol)
    # Always discover collisions independently before looking at any claims.
    decimal=s.reference_replay(m)
    measurements=independent_score(m,decimal)
    production,report=s.verify(m)
    independent_score(m,production)
    s.check_claims(data,m,production,report)
    quarter=s.simulate(m,s.DT/4)
    s.inspect_run(m,quarter)
    reference2=s.reference_replay(m,order=22,window=16)
    independent_score(m,reference2)
    close=study(m)
    run=production
    hit=run.hits[-1]
    c=run.catch
    catch=dict(machine=path.stem,target_s=s.LEAD+s.GRID[-1],
        mouth_s=c.entry_t,mouth_error_ms=report['entry_error_ms'],
        pad_s=hit.t,pad_error_ms=report['pad_error_ms'],rest_s=c.rest_t,
        roll_m=c.rolling_distance,wall_clearance_bound_m=c.clearance,
        contained=True,decimal_mouth_s=decimal.catch.entry_t,
        decimal_pad_s=decimal.hits[-1].t,decimal_rest_s=decimal.catch.rest_t)
    q=centers(run)
    turn,bend=angles(q)
    stats=dict(sha256=digest(path),**measurements,**report,solids_xyz_m=dimensions(m).tolist(),
        min_pass_gap_excluding_75ms_sides=close['minimum'],
        quarter_step=s.compare_runs(run,quarter),taylor_convergence=s.compare_runs(decimal,reference2),
        mean_abs_heading_change_deg=float(np.abs(turn).mean()),max_abs_heading_change_deg=float(np.max(np.abs(turn))),
        net_horizontal_turn_deg=float(turn.sum()),
        mean_3D_bend_deg=float(bend.mean()),
        horizontal_path_m=float(np.linalg.norm(np.diff(q[:,::2],axis=0),axis=1).sum()))
    return (run,decimal,stats,catch,close)


def ranges(runs):
    t=np.array([[h.t for h in run.hits[:25]] for run in runs]).T
    rows=[]
    for i,values in enumerate(t):
        rows.append(dict(number=i+1,note=s.NAMES[s.MIDI[i]],midi=s.MIDI[i],target_s=s.LEAD+s.GRID[i],
                  **dict(zip(['A_s','B_s','C_s'],values.tolist())),
                  spread_ms=float(np.ptp(values)*1000)))
    peak=max(rows,key=lambda r:r['spread_ms'])
    result=dict(max_spread_ms=peak['spread_ms'],at_note=peak['number'],name=peak['note'],
                tied_notes=[r['number'] for r in rows if r['spread_ms']==peak['spread_ms']],
                within_1ms=peak['spread_ms']<=1.)
    return rows,result


def verify(folder=L,dest=E,jobs=3):
    protocol=check()
    paths=[L/'A.json',folder/'B.json',folder/'C.json']
    dest.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        trials=list(pool.map(audit,paths))
    runs,refs,stats,catches,passing=zip(*trials)
    timing,measured=ranges(runs)
    second,independent=ranges(refs)
    csv_out(dest/'timing.csv',timing)
    csv_out(dest/'independent-timing.csv',second)
    csv_out(dest/'catches.csv',catches)
    points=dict(zip('ABC',map(centers,runs)))
    pairwise={a+b:compare(points[a],points[b]) for a,b in combinations('ABC',2)}
    duplicate=control(points['A'])
    smallest=min(row['normalized_rms'] for row in pairwise.values())
    assert smallest>=protocol['selection']['near_copy_if_normalized_residual_below']
    save(dest/'duplicate-control.json',duplicate)
    for name,record in zip('ABC',passing):
        save(dest/(name+'-clearance.json'),record)
    turn_rows=[]
    for i in range(23):
        row=dict(note=i+2)
        for k,pts in points.items():
            az,bend=angles(pts)
            row[k+'_horizontal_deg']=float(az[i])
            row[k+'_3D_deg']=float(bend[i])
        turn_rows.append(row)
    csv_out(dest/'turns.csv',turn_rows)
    report=dict(protocol_sha256=digest(HERE/'protocol.json'),machines=dict(zip('ABC',stats)),
                timing=measured,independent_timing=independent,pairs=pairwise,
                minimum_normalized_rms=smallest,control_residual=duplicate['normalized_rms'])
    save(dest/'verification.json',report)
    for k,row in report['machines'].items():
        print(k,'25/25 plus pad, retained.',row['timing_rmse_ms'],'ms RMS,',
              row['drop_height_m'],'m drop,',
              row['independent']['max_contact_time_difference_s'],'s vs Decimal.')
    print('Measured',measured,'Independent',independent)
    print('Normalized residuals',{k:round(row['normalized_rms'],6) for k,row in pairwise.items()})
    if not measured['within_1ms'] or not independent['within_1ms']:
        raise s.Invalid('Additional 1 ms spread target missed')
    return report


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--folder',type=Path,default=L)
    cli.add_argument('--output',type=Path,default=E)
    cli.add_argument('--jobs',type=int,default=3)
    args=cli.parse_args()
    verify(args.folder,args.output,args.jobs)
