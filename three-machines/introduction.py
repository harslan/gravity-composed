"""Find an opening that sees the first targets and the next overhead strike."""
from itertools import product
import numpy as np
from lock import E, load, save
from camera_plan import F, FIRST, FPS, CUT, ease, records, basis
from lens_path import rays, slabs, ring, disks


def ramp(t,a,b):
    x=np.clip((t-a)/(b-a),0,1)
    # Smooth acceleration at either end, longer central turn.
    k=.18
    return np.where(x<k,x*x/(2*k),np.where(x<1-k,x-k/2,1-k-(1-x)**2/(2*k)))/(1.-k)


def path(t,initial,base):
    x=np.arange(len(initial['yaw']))/FPS
    az=np.interp(t,x,initial['yaw'])
    b=np.interp(t,x,initial['pitch'])
    move=ramp(t,base['start'],base['end'])
    return base['yaw']*(1.-move)+az*move,base['tilt']*(1.-move)+b*move


def count(data,yaw,pitch,probes):
    a,b=np.radians(yaw),np.radians(pitch)
    ca,sa,cb,sb=np.cos(a),np.sin(a),np.cos(b),np.sin(b)
    fields=np.array([[ca,np.zeros_like(sa),-sa],[-sa*sb,cb,-ca*sb],[sa*cb,sb,ca*cb]])
    view=np.ascontiguousarray(np.moveaxis(fields,-1,0))
    occ=np.array([rays(ps,bodies,view,probes) for ps,bodies in data])>0
    return [int(occ[:,:,0].sum()),int(occ.sum()),int(occ.sum(2).max())]


def choose():
    rs=records()
    t=(FIRST+np.arange(CUT))/FPS
    opt=load(F/'optics.json')
    front=np.array([r.sample(t)[0]-r.run.hits[6].p for r in rs])
    tests=[]
    dense_t=(FIRST+np.arange((CUT-1)*10+1)/10)/FPS
    fine=[(r.sample(dense_t),slabs(r)) for r in rs]
    near=[(p[::10],b) for p,b in fine]
    for a0,b0,start,end in product(range(16,73,4),[62,64,65,66,68,70],
                                   [3.36,3.40,3.43,3.46,3.49,3.52,3.55],[4.,4.025,4.05,4.070]):
        info=dict(yaw=a0,tilt=b0,start=start,end=end)
        a,b=path(dense_t,opt,info)
        approach=front@basis(a[0],b[0])[:2].T
        # Vertical composition is most constrained. Keep clear space above
        # the approaching spheres and below all three of the next contacts.
        if approach[:,1].max()>.81 or approach[:,1].min()<.27:
            continue
        occ=count(near,a[::10],b[::10],ring(.01465,18))
        if occ[0]>0:
            continue
        sub=count(fine,a,b,disks())
        moving=np.diff(np.column_stack([a,b]),axis=0)*10*FPS
        speed=float(np.max(np.linalg.norm(moving,axis=1)))
        dx=approach[:,0]
        # At least two opposite projected bearings in the first image.
        if dx.min()>-.04 or dx.max()<.04:
            continue
        cost=occ[1]*60+sub[0]*900+sub[1]*.06+abs(a0-40.)*.4+.21*speed
        cost+=16*abs(b0-65)/10-6*np.ptp(dx)
        tests.append(dict(**info,rating=float(cost),speed=speed,first=approach.tolist(),frame=occ,dense=sub))
    tests.sort(key=lambda c:c['rating'])
    picked=tests[0]
    print('Openers considered after composition filters',len(tests),'winner',picked,flush=True)
    save(E/'opener.json',dict(alternatives=len(tests),top=tests[:20]))
    assert not picked['frame'][0]
    save(F/'opening.json',picked)


if __name__=='__main__':
    choose()
