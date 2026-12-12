"""Choose one fixed installation bearing for the winding instrument.

The geometric shape score is invariant to this angle. This is a one-time
physical mounting choice, subsequently re-shot, exported and replayed.
"""
import numpy as np
from math import pi
from lock import S,s,save,load
from clearance import study
from shapes import centers,align
from diagrams import records,metric,basis, csv_out
from optics import blocked,slabs,disks
from finalists import exact
from design import dimensions
import shutil


def survey(rs,out):
    # Compare C orientations in the world frame, always keeping A and B fixed.
    # Spread of displacement over all 24 notes, a readable crossing, limited
    # self-occlusion, and avoid nearly parallel flight on the teaser.
    t=np.arange(0,13.2,1/60)
    yaw=np.arange(-180,180,3)
    pitch=14.
    axes=np.array([basis(a,pitch) for a in yaw])
    views=[]
    for r in rs:
        result=blocked(r.sample(t),slabs(r),axes,disks())
        p=centers(r.run)
        chords=np.abs(np.diff(p,axis=0)@axes[:,0].T).sum(0)
        views.append(dict(occl=(result[:,:,0]>0).sum(1),full=(result>0).all(2).sum(1),
            X=chords,span=np.ptp(p@axes[:,0].T,axis=0)))
    A,B,C=views
    # A common azimuth on the side where 4 horizontal runs in B read well.
    score=A['X']+B['X']-1.5*(A['occl']+B['occl'])-4*(A['full']+B['full'])
    pick=int(np.argmax(score))
    scout=int(yaw[pick])
    # Pairwise displacement RMS is evaluated from real paths in a static
    # origin-only horizontal rotation. A fresh replay follows once selected.
    table=[]
    origin=np.stack([centers(r.run) for r in rs])
    d=np.diff(origin,axis=1)
    for i,z in enumerate(yaw):
        turn=(int(z)-scout+180)%360-180
        transform=basis(turn,0.)
        c=d[2]@transform
        motions=np.stack([d[0],d[1],c])
        delta=np.array([motions[a]-motions[b] for a,b in [(0,1),(0,2),(1,2)]])
        contrast=np.linalg.norm(delta,axis=2)
        mean=float(contrast.mean())
        separation=float(contrast.min(0).mean())
        length=float(abs((origin[2,19]-origin[2,12])@axes[i,0]))
        brightness=float(C['X'][i])
        cost=float(C['occl'][i]+3*C['full'][i])
        merit=6*separation+2.2*mean+.16*brightness+.6*length-.09*cost
        table.append(dict(degrees=turn,common_scout_deg=scout,mean_pairwise_m=mean,mean_closest_pair_m=separation,
                 visibility_cost=cost,projected_chords_m=brightness,crossing_m=length,merit=merit))
    rows=sorted(table,key=lambda z:-z['merit'])
    csv_out(out/'bearing.csv',rows)
    print('Scout',scout,'original',next(r for r in rows if r['degrees']==0),'preferred',rows[0])
    return rows[0]


def install(src,out):
    out.mkdir(exist_ok=True,parents=True)
    rs=records(src)
    a=survey(rs,out)
    cp=load(src/'checkpoint.json')
    shutil.copyfile(src/'B.json',out/'B.json')
    request=cp['requests']['C']
    request['bearings_rad']=(np.array(request['bearings_rad'])+np.deg2rad(a['degrees'])).tolist()
    m,hist=exact(np.array(request['bearings_rad']),np.array(request['speed_request_m_s']),request['twist_rad'])
    r,report=s.verify(m)
    sol=s.solution_data(m,r,report)
    s.check_claims(sol,m,r,report)
    save(out/'C.json',sol)
    pts=[centers(rr.run) for rr in rs]
    copy_test=align(pts[2],centers(r))
    assert copy_test['normalized_rms']<1.e-11
    pts[2]=centers(r)
    gap=[align(pts[i],pts[j])['normalized_rms'] for i,j in [(0,1),(0,2),(1,2)]]
    cp.update(installation=a,similarity_before_after=copy_test,height_iterations=hist,input=src.name,
              residuals=gap,least=min(gap))
    save(out/'checkpoint.json',cp)
    print('After re-shooting',gap,'mounted C vs input',copy_test['normalized_rms'],dimensions(m))
    print('Strongest interval',max(metric(records(out)),key=lambda x:x['rms_pair_displacement_m']))


if __name__=='__main__':
    install(S/'guarded',S/'installation')
