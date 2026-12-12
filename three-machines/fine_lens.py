"""Local sight-line refinements. All motion here is motion of the studios."""
import argparse
from math import cos, sin, pi
import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d
from lens_path import FRAMES, FPS, records, count, E, D, load, save, slabs, ring


@njit
def cost_part(q, samples, boxes, start, end, detail):
    # Test 1200 Hz center rays, 240 Hz guarded rays and a group of near-edge
    # disk probes at the release-locked 60 fps exposures. All instruments use
    # the very same optical axis. Inflate half dimensions for angular margin.
    price = 0.
    step = 20
    for frame in range(start,end):
        for j in range(step):
            k=frame*step+j
            alpha=j/step
            a=(q[frame,0]+(q[frame+1,0]-q[frame,0])*alpha)*pi/180
            b=(q[frame,1]+(q[frame+1,1]-q[frame,1])*alpha)*pi/180
            ca,sa,cb,sb=cos(a),sin(a),cos(b),sin(b)
            ex,ey,ez = sa*cb,sb,ca*cb
            for m in range(3):
                x,y,z=samples[m,k,0],samples[m,k,1],samples[m,k,2]
                for l in range(25):
                    box=boxes[m,l]
                    dx,dy,dz=x-box[0,0],y-box[0,1],z-box[0,2]
                    dep=dx*ex+dy*ey+dz*ez
                    if dep>.17 or dx*dx+dy*dy+dz*dz-dep*dep>.18**2:
                        continue
                    # For three levels of padding, does a forward ray ever
                    # enter the box? Keep the last test very near the edge.
                    for h in range(3 if j==0 else 2 if j%5==0 else 1):
                        pad=.003 if h==0 else .008 if h==1 else .0125
                        lo,hi=0.,30.
                        for axis in range(3):
                            ux,uy,uz=box[1+axis,0],box[1+axis,1],box[1+axis,2]
                            d=ux*ex+uy*ey+uz*ez
                            off=ux*dx+uy*dy+uz*dz
                            r=box[4,axis]+pad
                            if abs(d)<1.e-9:
                                if abs(off)>r:
                                    hi=-1.
                                    break
                            else:
                                t=-off/d
                                rad=r/abs(d)
                                lo=max(lo,t-rad)
                                hi=min(hi,t+rad)
                                if hi<lo:
                                    break
                        if hi>lo:
                            price+=3000. if h==0 else 8. if h==1 else 1.
                    if j==0:
                        for u in range(12):
                            r=.01465
                            ox=r*cos(pi*u/6.)
                            oy=r*sin(pi*u/6.)
                            tx=dx+ca*ox-sa*sb*oy
                            ty=dy+cb*oy
                            tz=dz-sa*ox-ca*sb*oy
                            lo,hi=0.,30.
                            for axis in range(3):
                                ux,uy,uz=box[1+axis,0],box[1+axis,1],box[1+axis,2]
                                d=ux*ex+uy*ey+uz*ez
                                off=ux*tx+uy*ty+uz*tz
                                r=box[4,axis]
                                if abs(d)<1.e-9:
                                    if abs(off)>r:
                                        hi=-1.
                                        break
                                else:
                                    t=-off/d
                                    rad=r/abs(d)
                                    lo=max(lo,t-rad)
                                    hi=min(hi,t+rad)
                                    if hi<lo:
                                        break
                            if hi>lo:
                                price+=26.
    return price


def objective(q):
    velocity=np.linalg.norm(np.diff(q,axis=0),axis=-1)*60
    accel=np.linalg.norm(np.diff(q,n=2,axis=0),axis=-1)*3600
    return float(.009*np.sum((q[:,0]-40)**2+(q[:,1]-20)**2)/60+
                 .012*velocity@velocity/60+.0009*accel@accel/60+
                 .15*max(0.,velocity.max()-28.)**2+.001*max(0.,accel.max()-135.)**2)


def change(q,t,w):
    # Compact finite support guarantees a truly local edit.
    strength=np.clip(1.-((FRAMES-t)/w)**2,0.,1.)**3
    begin=max(0,int(np.floor((t-w)*FPS))-1)
    end=min(len(FRAMES)-1,int(np.ceil((t+w)*FPS))+1)
    return strength[:,None],begin,end


def refine(rs):
    initial=load(E/'joint-lens-study.json')['selected']
    old=np.column_stack((initial['yaw'],initial['pitch']))
    t=np.arange((len(FRAMES)-1)*20+1)/(FPS*20)
    points=np.ascontiguousarray([r.sample(t) for r in rs])
    boxes=np.array([slabs(r) for r in rs])
    price=lambda q,i=0,j=len(FRAMES)-1: cost_part(q,points,boxes,i,j,0)
    print('Initial penalty',price(old),'motion',objective(old),flush=True)
    best=old
    history=[]
    for seed,sigma in [(732,4.),(311,7.)]:
        rng=np.random.default_rng(seed)
        q=gaussian_filter1d(old,sigma,axis=0,mode='nearest')
        for step in range(5):
            amplitude=[8.,4.,2.,1.,.5][step]
            anchors=[3.13,4.068,4.21,5.32,6.38,6.761,7.405,10.613,11.295]
            anchors.extend(np.arange(2.45,12.35,.39)+rng.uniform(-.1,.1))
            if step>0:
                rng.shuffle(anchors)
            for x in anchors:
                width=rng.uniform(.52,1.17)
                f,i,j=change(q,x,width)
                current=price(q,i,j)+objective(q)
                choice=q
                for angle in np.arange(12)*np.pi/6.:
                    for size in [amplitude,.35*amplitude]:
                        trial=q+np.array([cos(angle),sin(angle)])*size*f
                        val=price(trial,i,j)+objective(trial)
                        if val<current-1.e-6:
                            choice=trial
                            current=val
                q=choice
            # Compare each local batch to its smoothed alternatives.
            alternatives=[q,gaussian_filter1d(q,2.,axis=0),gaussian_filter1d(q,4.,axis=0)]
            q=min(alternatives,key=lambda p:price(p)+objective(p))
            if price(q)+objective(q)<price(best)+objective(best):
                best=q
            info=dict(seed=seed,step=step,cost=price(q),motion=objective(q),disk=count(rs,q,10))
            history.append(info)
            print(info,flush=True)
    heights=np.diff(best,axis=0)
    out=dict(az=40,yaw=best[:,0].tolist(),pitch=best[:,1].tolist(),
             max_speed_deg_s=float(FPS*np.max(np.linalg.norm(heights,axis=1))),
             mean_speed_deg_s=float(FPS*np.mean(np.linalg.norm(heights,axis=1))))
    return dict(selected=out,history=history,
        disk=count(rs,best,40,details=True),rim=count(rs,best,1,ring(.01465,24)))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--promote',action='store_true')
    args=p.parse_args()
    outcome=refine(records())
    save(E/'lens-refinement.json',outcome)
    print('Dense',outcome['disk'],'Outer',outcome['rim'])
    if args.promote:
        assert not outcome['disk']['frames']['center']
        save(D/'optics.json',outcome['selected'])
