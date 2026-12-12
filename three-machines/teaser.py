"""Scout the first shot with both the airborne marble and bar seven in view."""
from camera_plan import *


def compare_views():
    rs=records()
    t=np.arange(FIRST,FIRST+CUT)/FPS
    pick=np.array([r.run.hits[6].p for r in rs])
    traces=np.stack([r.sample(t) for r in rs])
    rows=[]
    for angle in [40,165]:
        for power in [0.,45.,50.,55.,60.,65.,70.]:
            for finish in [3.96,4.06]:
                p=tilt(t)
                if power:
                    p=power+(p-power)*ease((t-3.56)/(finish-3.56))
                axes=np.array([basis(angle,b) for b in p])
                oc=check_view(rs,t,angle,p)
                rel=(traces[:,0,:]-pick)@axes[0,:2].T
                rows.append(dict(az=angle,first=p[0],end=finish,center_count=int(np.sum(oc[:,:,0]>0)),
                           partial_probes=int(np.sum(oc>0)),deltas=rel.tolist()))
    save(E/'teaser-study.json',rows)
    for row in rows:
        if row['az']==40 and row['end']==4.06: print(row)


if __name__=='__main__':
    compare_views()
